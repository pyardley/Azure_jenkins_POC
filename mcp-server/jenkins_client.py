"""Read-only Jenkins client limited to job/hwf-publicapp."""

import os
import re

import httpx


class JenkinsClientError(Exception):
    pass


JOB = os.environ.get("JENKINS_JOB", "hwf-publicapp")

_ALLOWED = re.compile(
    r"^/job/%s(?:/\d+)?"
    r"(?:/api/json|/testReport/api/json|/consoleText)$" % re.escape(JOB)
)


def assert_allowed_path(path):
    if not isinstance(path, str) or not path.startswith("/") or ".." in path or "\\" in path:
        raise JenkinsClientError("Refused. This server only reads job/%s build data." % JOB)
    lowered = path.lower()
    if lowered.startswith("/credentials") or lowered.startswith("/script") or _ALLOWED.match(path) is None:
        raise JenkinsClientError("Refused. This server only reads job/%s build data." % JOB)


class JenkinsClient:
    def __init__(self):
        base = os.environ.get("JENKINS_URL", "").rstrip("/")
        user = os.environ.get("JENKINS_USER", "")
        token = os.environ.get("JENKINS_API_TOKEN", "")
        if not base or not user or not token:
            raise JenkinsClientError("Jenkins connection settings are missing.")
        self._client = httpx.Client(
            base_url=base,
            auth=(user, token),
            timeout=120.0,
            follow_redirects=False,
        )

    def close(self):
        self._client.close()

    def get(self, path, params=None):
        assert_allowed_path(path)
        try:
            response = self._client.get(path, params=params)
        except httpx.HTTPError as exc:
            raise JenkinsClientError("Could not reach Jenkins: %s" % exc) from exc
        if response.status_code != 200:
            detail = " ".join(response.text[:300].split())
            raise JenkinsClientError("Jenkins returned HTTP %s for %s. %s" % (response.status_code, path, detail))
        if "text/html" in response.headers.get("content-type", ""):
            raise JenkinsClientError("Jenkins returned HTML for %s." % path)
        return response

    def get_text(self, path, params=None):
        response = self.get(path, params=params)
        content = response.content
        if len(content) > 8_000_000:
            content = content[-8_000_000:]
        return content.decode("utf-8", errors="replace")

    def get_json(self, path, params=None):
        return self.get(path, params=params).json()
