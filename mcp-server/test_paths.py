"""Path allow-list checks. No Jenkins connection."""

from jenkins_client import JenkinsClientError, assert_allowed_path


def refuses(path):
    try:
        assert_allowed_path(path)
    except JenkinsClientError:
        return
    raise SystemExit("allowed " + path)


def allows(path):
    assert_allowed_path(path)


allows("/job/hwf-publicapp/api/json")
allows("/job/hwf-publicapp/4/api/json")
allows("/job/hwf-publicapp/4/testReport/api/json")
allows("/job/hwf-publicapp/4/consoleText")

refuses("/script")
refuses("/credentials/store/system/domain/_/api/json")
refuses("/job/other/api/json")
refuses("/job/sample-app/api/json")
refuses("/job/hwf-publicapp/build")
refuses("/job/hwf-publicapp/4/build")
refuses("/job/hwf-publicapp/../credentials")
refuses("/job/hwf-publicapp/4/artifact/build-summary.txt")
refuses("job/hwf-publicapp/api/json")

print("path checks passed")
