"""Write redacted failure bundles for recent hwf-publicapp builds.

The files land in bundles/ so this GitHub repo can serve them without a
Jenkins login. Jenkins basic auth is used only against the local controller.
"""

import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

from write_summary import (
    TAIL_LINES,
    build_summary,
    failing_from_report,
    flags_from_console,
)

ROOT = Path(__file__).resolve().parents[2]
JOB = "hwf-publicapp"


def clean_console_text_adapter(text):
    from redact import clean_console
    return clean_console(text)


def load_env(path):
    values = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        values[key.strip()] = value.strip()
    return values


def request(base, user, token, path):
    url = base.rstrip("/") + path
    manager = urllib.request.HTTPPasswordMgrWithPriorAuth()
    manager.add_password(None, url, user, token, is_authenticated=True)
    opener = urllib.request.build_opener(urllib.request.HTTPBasicAuthHandler(manager))
    try:
        with opener.open(url, timeout=120) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()


def parameter(payload, name):
    for action in payload.get("actions") or []:
        if not isinstance(action, dict):
            continue
        for item in action.get("parameters") or []:
            if isinstance(item, dict) and item.get("name") == name:
                return str(item.get("value"))
    return "unknown"


def main():
    env = load_env(ROOT / ".env")
    base = os.environ.get("JENKINS_URL", "http://127.0.0.1:%s" % env.get("JENKINS_HTTP_PORT", "8081"))
    user = os.environ.get("MCP_READER_USER", env.get("MCP_READER_USER", "mcp-reader"))
    token = os.environ.get("MCP_READER_API_TOKEN", env.get("MCP_READER_API_TOKEN", ""))
    if not token:
        sys.exit("MCP_READER_API_TOKEN is missing")

    status, body = request(base, user, token, "/job/%s/api/json?tree=builds[number,result]{0,20}" % JOB)
    if status != 200:
        sys.exit("Jenkins build list returned HTTP %s" % status)
    builds = json.loads(body.decode("utf-8", errors="replace")).get("builds") or []
    out_dir = ROOT / "bundles"
    out_dir.mkdir(exist_ok=True)
    index = [
        "# Failure bundles",
        "",
        "Redacted build summaries for the local `hwf-publicapp` job. GitHub can serve these files without a Jenkins login.",
        "Each file is the failure bundle: result, failure mode, runtime flags, failing tests, and the last %s console lines." % TAIL_LINES,
        "",
        "| Build | Result | Mode | File |",
        "| :--- | :--- | :--- | :--- |",
    ]
    for build in builds:
        number = build.get("number")
        status, body = request(
            base,
            user,
            token,
            "/job/%s/%s/api/json?tree=number,result,actions[parameters[name,value]]" % (JOB, number),
        )
        if status != 200:
            sys.exit("Build %s returned HTTP %s" % (number, status))
        payload = json.loads(body.decode("utf-8", errors="replace"))
        report_status, report_body = request(base, user, token, "/job/%s/%s/testReport/api/json" % (JOB, number))
        failing = []
        if report_status == 200:
            failing = failing_from_report(json.loads(report_body.decode("utf-8", errors="replace")))
        log_status, log_body = request(base, user, token, "/job/%s/%s/consoleText" % (JOB, number))
        if log_status != 200:
            sys.exit("Console for build %s returned HTTP %s" % (number, log_status))
        console = clean_console_text_adapter(log_body.decode("utf-8", errors="replace"))
        mode = parameter(payload, "FAILURE_MODE")
        result = payload.get("result") or "RUNNING"
        summary = build_summary(
            number,
            result,
            mode,
            failing,
            flags_from_console(console),
            "\n".join(console.splitlines()[-TAIL_LINES:]),
        )
        name = "build-%s.txt" % number
        (out_dir / name).write_text(summary, encoding="utf-8", newline="\n")
        index.append("| %s | %s | `%s` | [%s](%s) |" % (number, result, mode, name, name))
    index.append("")
    (out_dir / "README.md").write_text("\n".join(index), encoding="utf-8", newline="\n")
    print("wrote %s bundles" % len(builds))


if __name__ == "__main__":
    main()
