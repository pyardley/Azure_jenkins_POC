"""Push one build-summary.txt to a GitHub repository.

Publishing is off unless PUBLISH_FAILURE_BUNDLE is true. The repository,
branch, and directory come from the environment, then from
pipeline/bundle-target.env. The token is BUNDLE_GITHUB_TOKEN and is never
printed.
"""

import argparse
import base64
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

API = "https://api.github.com"
REPO_PATTERN = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
REF_PATTERN = re.compile(r"^[A-Za-z0-9_./-]+$")


def load_target_file():
    path = Path(__file__).resolve().parent.parent / "bundle-target.env"
    values = {}
    if not path.is_file():
        return values
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        values[key.strip()] = value.strip()
    return values


def setting(values, name, default=""):
    env = os.environ.get(name)
    if env is not None and env.strip() != "":
        return env.strip()
    if values.get(name, "").strip() != "":
        return values[name].strip()
    return default


def enabled(value):
    return value.strip().lower() in ("1", "true", "yes")


def request(method, url, token, payload=None):
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "hwf-failure-bundle",
    }
    if token:
        headers["Authorization"] = "Bearer " + token
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=60) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()


def failure_mode_of(text):
    for line in text.splitlines():
        if line.startswith("failure_mode:"):
            return line.split(":", 1)[1].strip() or "unknown"
    return "unknown"


def result_of(text):
    for line in text.splitlines():
        if line.startswith("result:"):
            return line.split(":", 1)[1].strip() or "unknown"
    return "unknown"


def upsert(repo, branch, path, content, token, message):
    encoded = base64.b64encode(content.encode("utf-8")).decode("ascii")
    url = "%s/repos/%s/contents/%s?ref=%s" % (API, repo, path, branch)
    status, body = request("GET", url, token)
    sha = None
    if status == 200:
        sha = json.loads(body.decode("utf-8")).get("sha")
    elif status != 404:
        sys.exit("GitHub returned HTTP %s reading %s" % (status, path))
    payload = {"message": message, "content": encoded, "branch": branch}
    if sha:
        payload["sha"] = sha
    put_url = "%s/repos/%s/contents/%s" % (API, repo, path)
    status, body = request("PUT", put_url, token, payload)
    if status not in (200, 201):
        sys.exit("GitHub returned HTTP %s writing %s" % (status, path))


def update_index(repo, branch, directory, build_number, summary, token):
    path = directory + "/README.md"
    url = "%s/repos/%s/contents/%s?ref=%s" % (API, repo, path, branch)
    status, body = request("GET", url, token)
    if status == 200:
        payload = json.loads(body.decode("utf-8"))
        current = base64.b64decode(payload.get("content") or "").decode("utf-8", errors="replace")
    elif status == 404:
        current = "\n".join([
            "# Failure bundles",
            "",
            "Redacted build summaries. GitHub can serve these files without a Jenkins login.",
            "",
            "| Build | Result | Mode | File |",
            "| :--- | :--- | :--- | :--- |",
            "",
        ])
    else:
        sys.exit("GitHub returned HTTP %s reading %s" % (status, path))
    name = "build-%s.txt" % build_number
    row = "| %s | %s | `%s` | [%s](%s) |" % (build_number, result_of(summary), failure_mode_of(summary), name, name)
    lines = [line for line in current.splitlines() if not line.startswith("| %s |" % build_number)]
    inserted = False
    rewritten = []
    for line in lines:
        rewritten.append(line)
        if (not inserted) and line.startswith("| :---"):
            rewritten.append(row)
            inserted = True
    if not inserted:
        rewritten.append(row)
    upsert(repo, branch, path, "\n".join(rewritten).rstrip() + "\n", token, "Record failure bundle %s" % build_number)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--file", required=True)
    parser.add_argument("--build-number", required=True)
    args = parser.parse_args()
    values = load_target_file()
    if not enabled(setting(values, "PUBLISH_FAILURE_BUNDLE", "false")):
        print("GitHub publish is off. The bundle stays a Jenkins artifact.")
        return
    repo = setting(values, "BUNDLE_GITHUB_REPO")
    branch = setting(values, "BUNDLE_GITHUB_BRANCH", "main")
    directory = setting(values, "BUNDLE_GITHUB_DIR", "bundles").strip("/")
    token = setting(values, "BUNDLE_GITHUB_TOKEN")
    if REPO_PATTERN.fullmatch(repo) is None:
        sys.exit("BUNDLE_GITHUB_REPO must be owner/name")
    if REF_PATTERN.fullmatch(branch) is None or ".." in branch:
        sys.exit("BUNDLE_GITHUB_BRANCH is invalid")
    if not directory or ".." in directory or directory.startswith("/"):
        sys.exit("BUNDLE_GITHUB_DIR is invalid")
    if not token:
        sys.exit("BUNDLE_GITHUB_TOKEN is missing")
    summary = Path(args.file).read_text(encoding="utf-8")
    bundle_path = "%s/build-%s.txt" % (directory, args.build_number)
    upsert(repo, branch, bundle_path, summary, token, "Record failure bundle %s" % args.build_number)
    update_index(repo, branch, directory, args.build_number, summary, token)
    print("published %s to %s (%s)" % (bundle_path, repo, branch))


if __name__ == "__main__":
    main()
