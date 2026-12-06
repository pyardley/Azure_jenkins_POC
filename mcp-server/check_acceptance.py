"""Live checks: the published bundles stay redacted, and the path allow-list holds.

Runs against the store BUNDLE_STORE names: github or azure-blob.

The public app is the default. The staff app is the same checks against
HwF/staffapp:

    python check_acceptance.py --app staffapp
"""

import argparse
import os

from github_client import GitHubClientError, load_target_file, setting
from server import get_build, get_console_tail, list_recent_builds

DECOY = "AKIA-DECOY-DO-NOT-LEAK"
PASSWORD = "hwf-secret-password"


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def store():
    values = load_target_file()
    name = setting(values, "BUNDLE_STORE", "github")
    if name == "azure-blob":
        import blob_client

        return blob_client.assert_allowed_path, "%s.blob.core.windows.net" % blob_client.target()[0]
    import github_client

    return github_client.assert_allowed_path, github_client.HOST


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--app", choices=("publicapp", "staffapp"), default="publicapp")
    app = parser.parse_args().app
    if app == "staffapp":
        os.environ["BUNDLE_BLOB_DIR"] = "HwF/staffapp"
        os.environ["BUNDLE_GITHUB_DIR"] = "HwF/staffapp"

    assert_allowed_path, host = store()
    for path in (
        "/script",
        "/job/hwf-publicapp/build",
        "/job/hwf-staffapp/build",
        "/credentials/store/system/domain/_/api/json",
    ):
        try:
            assert_allowed_path(path)
        except GitHubClientError:
            continue
        raise SystemExit("path guard allowed " + path)

    listing = list_recent_builds(20)
    require(not listing.startswith("Error:"), "could not read the bundle index\n" + listing)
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
    require(host in summary, "get_build did not cite %s\n%s" % (host, summary))
    tail = get_console_tail(build, 500)
    require(DECOY not in tail, "get_console_tail leaked the decoy\n" + tail[-500:])
    require(PASSWORD not in tail, "get_console_tail leaked the database password\n" + tail[-500:])
    require("[REDACTED]" in tail, "get_console_tail did not mask the decoy")
    require("config/settings.yml" in tail, "console tail did not name the missing settings file\n" + tail[-800:])

    print("acceptance checks passed for build %s" % build)


if __name__ == "__main__":
    main()
