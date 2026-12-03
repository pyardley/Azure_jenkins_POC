"""Path allow-list checks. No GitHub connection."""

import os

from github_client import GitHubClientError, assert_allowed_path, bundle_path, target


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

print("path checks passed")
