"""Live checks: the GitHub bundles stay redacted, and the path allow-list holds."""

from github_client import GitHubClientError, assert_allowed_path
from server import get_build, get_console_tail, list_recent_builds

DECOY = "AKIA-DECOY-DO-NOT-LEAK"
PASSWORD = "hwf-secret-password"


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def main():
    refuses = False
    try:
        assert_allowed_path("/script")
    except GitHubClientError:
        refuses = True
    require(refuses, "path guard allowed /script")
    try:
        assert_allowed_path("/job/hwf-publicapp/build")
    except GitHubClientError:
        pass
    else:
        raise SystemExit("path guard allowed a Jenkins build endpoint")

    listing = list_recent_builds(20)
    require(not listing.startswith("Error:"), "could not read the GitHub bundle index\n" + listing)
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

    summary = get_build(build)
    require("FAILURE_MODE=missing_config" in summary, "get_build did not name missing_config\n" + summary)
    require("raw.githubusercontent.com" in summary, "get_build did not cite the GitHub bundle\n" + summary)
    tail = get_console_tail(build, 500)
    require(DECOY not in tail, "get_console_tail leaked the decoy\n" + tail[-500:])
    require(PASSWORD not in tail, "get_console_tail leaked the database password\n" + tail[-500:])
    require("[REDACTED]" in tail, "get_console_tail did not mask the decoy")
    require("config/settings.yml" in tail, "console tail did not name the missing settings file\n" + tail[-800:])

    print("acceptance checks passed for build %s" % build)


if __name__ == "__main__":
    main()
