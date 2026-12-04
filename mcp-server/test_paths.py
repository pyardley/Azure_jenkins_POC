"""Path allow-list checks. No GitHub connection."""

import os
import tempfile

from github_client import (
    GitHubClientError,
    app_material,
    assert_allowed_path,
    auth_headers,
    bundle_path,
    public_error,
    read_token,
    target,
)


def refuses(path):
    try:
        assert_allowed_path(path)
    except GitHubClientError:
        return
    raise SystemExit("allowed " + path)


def allows(path):
    assert_allowed_path(path)


owner, repo, ref, directory = target()
allows(bundle_path("README.md"))
allows(bundle_path("build-10.txt"))
prefix = "/%s/%s/%s/%s/" % (owner, repo, ref, directory)

refuses("/script")
refuses("/credentials/store/system/domain/_/api/json")
refuses("/job/hwf-publicapp/api/json")
refuses(prefix + "../.env")
refuses("/%s/other/%s/%s/build-10.txt" % (owner, ref, directory))
refuses("/%s/%s/%s/README.md" % (owner, repo, ref))
refuses(prefix + "build-0.txt")
refuses(prefix.lstrip("/") + "README.md")

os.environ["BUNDLE_GITHUB_DIR"] = "../secret"
try:
    target()
except GitHubClientError:
    pass
else:
    raise SystemExit("accepted a bundle directory containing ..")
del os.environ["BUNDLE_GITHUB_DIR"]

os.environ.pop("BUNDLE_GITHUB_READ_TOKEN", None)
if read_token() != "" or "Authorization" in auth_headers():
    raise SystemExit("anonymous read sent a token")

token_file = tempfile.NamedTemporaryFile("w", encoding="utf-8", delete=False)
token_file.write("BUNDLE_GITHUB_READ_TOKEN=from-the-target-file\n")
token_file.close()
os.environ["BUNDLE_TARGET_FILE"] = token_file.name
try:
    if read_token() != "":
        raise SystemExit("read token was taken from the target file")
finally:
    del os.environ["BUNDLE_TARGET_FILE"]
    os.unlink(token_file.name)

os.environ["BUNDLE_GITHUB_READ_TOKEN"] = "read-token-for-test"
if auth_headers().get("Authorization") != "Bearer read-token-for-test":
    raise SystemExit("read token was not sent as a Bearer header")
hidden = public_error("failed while using read-token-for-test")
if "read-token-for-test" in hidden or "[REDACTED]" not in hidden:
    raise SystemExit("read token leaked into an error")
del os.environ["BUNDLE_GITHUB_READ_TOKEN"]
if "Authorization" in auth_headers():
    raise SystemExit("clearing the read token left the header in place")

empty_app = tempfile.mkdtemp()
os.environ["BUNDLE_GITHUB_APP_DIR"] = empty_app
try:
    if app_material() is not None:
        raise SystemExit("an empty app directory was treated as a GitHub App")
finally:
    del os.environ["BUNDLE_GITHUB_APP_DIR"]
    os.rmdir(empty_app)

print("path checks passed")
