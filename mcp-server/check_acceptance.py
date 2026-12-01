"""Live checks: redaction, the job allow-list, and a 403 on build."""

import os

import httpx

from jenkins_client import JenkinsClient, JenkinsClientError, assert_allowed_path
from server import get_console_tail, list_recent_builds

DECOY = "AKIA-DECOY-DO-NOT-LEAK"
PASSWORD = "hwf-secret-password"


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def main():
    require("SEED_API_TOKEN" not in os.environ, "mcp environment includes SEED_API_TOKEN")
    refuses = False
    try:
        assert_allowed_path("/script")
    except JenkinsClientError:
        refuses = True
    require(refuses, "path guard allowed /script")
    try:
        assert_allowed_path("/job/hwf-publicapp/build")
    except JenkinsClientError:
        pass
    else:
        raise SystemExit("path guard allowed the build endpoint")

    listing = list_recent_builds(20)
    require(DECOY not in listing, "list_recent_builds leaked the decoy\n" + listing)
    build = None
    for line in listing.splitlines():
        if "failure_mode=missing_config" not in line:
            continue
        for part in line.split():
            if part.startswith("number="):
                build = int(part.split("=", 1)[1])
                break
        break
    require(build is not None, "no missing_config build in:\n" + listing)

    raw = JenkinsClient().get_text("/job/hwf-publicapp/%s/consoleText" % build)
    require(DECOY in raw, "fixture console did not contain the decoy, so redaction was not tested")
    tail = get_console_tail(build, 500)
    require(DECOY not in tail, "get_console_tail leaked the decoy\n" + tail[-500:])
    require(PASSWORD not in tail, "get_console_tail leaked the database password\n" + tail[-500:])
    require("[REDACTED]" in tail, "get_console_tail did not mask the decoy")
    require("config/settings.yml" in tail, "console tail did not name the missing settings file\n" + tail[-800:])

    base = os.environ["JENKINS_URL"].rstrip("/")
    auth = (os.environ["JENKINS_USER"], os.environ["JENKINS_API_TOKEN"])
    with httpx.Client(auth=auth, timeout=30.0, follow_redirects=False) as http:
        crumb_response = http.get(base + "/crumbIssuer/api/json")
        crumb_response.raise_for_status()
        crumb = crumb_response.json()
        response = http.post(
            base + "/job/hwf-publicapp/buildWithParameters",
            params={"FAILURE_MODE": "none"},
            headers={crumb["crumbRequestField"]: crumb["crumb"]},
            data="",
        )
        require(response.status_code == 403, "build returned HTTP %s" % response.status_code)
        require("Job/Build" in response.text, "403 body did not mention Job/Build")

    print("acceptance checks passed for build %s" % build)


if __name__ == "__main__":
    main()
