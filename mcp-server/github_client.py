"""Read-only client for the failure bundles published in this GitHub repo."""

import os
import re

import httpx


class GitHubClientError(Exception):
    pass


OWNER = os.environ.get("GITHUB_OWNER", "pyardley")
REPO = os.environ.get("GITHUB_REPO", "Jenkins_HwF_POC")
REF = os.environ.get("GITHUB_REF", "main")
HOST = "raw.githubusercontent.com"

_NAME = re.compile(r"[A-Za-z0-9_.-]+")
_FILE = re.compile(r"README\.md|build-[1-9]\d*\.txt")


def _settings():
    if not (_NAME.fullmatch(OWNER) and _NAME.fullmatch(REPO) and _NAME.fullmatch(REF)):
        raise GitHubClientError("GitHub repository settings are invalid.")
    return OWNER, REPO, REF


def bundle_path(name):
    owner, repo, ref = _settings()
    if not isinstance(name, str) or _FILE.fullmatch(name) is None:
        raise GitHubClientError("Refused. This server only reads published build bundles.")
    return "/%s/%s/%s/bundles/%s" % (owner, repo, ref, name)


def assert_allowed_path(path):
    owner, repo, ref = _settings()
    prefix = "/%s/%s/%s/bundles/" % (owner, repo, ref)
    if not isinstance(path, str) or not path.startswith("/") or ".." in path or "\\" in path:
        raise GitHubClientError("Refused. This server only reads published build bundles.")
    if not path.startswith(prefix) or _FILE.fullmatch(path[len(prefix):]) is None:
        raise GitHubClientError("Refused. This server only reads published build bundles.")


class GitHubClient:
    def __init__(self):
        _settings()
        self._cache = {}
        self._client = httpx.Client(
            base_url="https://%s" % HOST,
            timeout=60.0,
            follow_redirects=False,
            headers={"Accept": "text/plain"},
        )

    def close(self):
        self._client.close()

    def get_text(self, name):
        if name in self._cache:
            return self._cache[name]
        path = bundle_path(name)
        assert_allowed_path(path)
        try:
            response = self._client.get(path)
        except httpx.HTTPError as exc:
            raise GitHubClientError("Could not reach GitHub: %s" % exc) from exc
        if response.status_code == 404:
            raise GitHubClientError("GitHub returned HTTP 404 for bundles/%s." % name)
        if response.status_code != 200:
            raise GitHubClientError("GitHub returned HTTP %s for bundles/%s." % (response.status_code, name))
        if "text/html" in response.headers.get("content-type", ""):
            raise GitHubClientError("GitHub returned HTML for bundles/%s." % name)
        text = response.text
        if len(text) > 2_000_000:
            text = text[-2_000_000:]
        self._cache[name] = text
        return text

    def source(self, name):
        owner, repo, ref = _settings()
        return "https://%s/%s/%s/%s/bundles/%s" % (HOST, owner, repo, ref, name)
