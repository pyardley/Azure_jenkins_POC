"""Path allow-list checks. No GitHub connection."""

from github_client import GitHubClientError, assert_allowed_path


def refuses(path):
    try:
        assert_allowed_path(path)
    except GitHubClientError:
        return
    raise SystemExit("allowed " + path)


def allows(path):
    assert_allowed_path(path)


allows("/pyardley/Jenkins_HwF_POC/main/bundles/README.md")
allows("/pyardley/Jenkins_HwF_POC/main/bundles/build-10.txt")

refuses("/script")
refuses("/credentials/store/system/domain/_/api/json")
refuses("/job/hwf-publicapp/api/json")
refuses("/pyardley/Jenkins_HwF_POC/main/bundles/../.env")
refuses("/pyardley/other/main/bundles/build-10.txt")
refuses("/pyardley/Jenkins_HwF_POC/main/README.md")
refuses("/pyardley/Jenkins_HwF_POC/main/bundles/build-0.txt")
refuses("pyardley/Jenkins_HwF_POC/main/bundles/README.md")

print("path checks passed")
