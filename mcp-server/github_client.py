"""Read-only client for the failure bundles named in pipeline/bundle-target.env.

BUNDLE_GITHUB_REPO, BUNDLE_GITHUB_BRANCH, and BUNDLE_GITHUB_DIR come from the
environment when set, and otherwise from that file. The same names are what
publish_bundle.py uses.

BUNDLE_GITHUB_READ_TOKEN is optional and is read only from the environment.
Empty means the request stays anonymous, which is how a public repository is
read. A private repository needs a token that can read file contents. The
token is sent as a Bearer header and is never taken from bundle-target.env.

A GitHub App is preferred when pipeline/github-app/private-key.pem and app.env
are present, or when BUNDLE_GITHUB_APP_ID and BUNDLE_GITHUB_APP_PRIVATE_KEY_FILE
are set. The client signs a short-lived JWT and exchanges it for an installation
token with Contents read. That token is not stored.
"""

import base64
import json
import os
import re
import time
from pathlib import Path

import httpx


class GitHubClientError(Exception):
    pass


HOST = "raw.githubusercontent.com"
MAX_BYTES = 2_000_000
_REPO = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
_REF = re.compile(r"^[A-Za-z0-9_./-]+$")
_FILE = re.compile(r"README\.md|build-[1-9]\d*\.txt")


def load_target_file():
    candidates = []
    override = os.environ.get("BUNDLE_TARGET_FILE", "").strip()
    if override:
        candidates.append(Path(override))
    here = Path(__file__).resolve().parent
    candidates.append(here / "bundle-target.env")
    candidates.append(here.parent / "pipeline" / "bundle-target.env")
    values = {}
    for path in candidates:
        if not path.is_file():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#") or "=" not in stripped:
                continue
            key, value = stripped.split("=", 1)
            values[key.strip()] = value.strip()
        return values
    return values


def setting(values, name, default=""):
    env = os.environ.get(name)
    if env is not None and env.strip() != "":
        return env.strip()
    if values.get(name, "").strip() != "":
        return values[name].strip()
    return default


def target():
    values = load_target_file()
    repo = setting(values, "BUNDLE_GITHUB_REPO")
    branch = setting(values, "BUNDLE_GITHUB_BRANCH", "main")
    directory = setting(values, "BUNDLE_GITHUB_DIR", "bundles").strip("/")
    if _REPO.fullmatch(repo) is None:
        raise GitHubClientError("BUNDLE_GITHUB_REPO must be owner/name")
    if _REF.fullmatch(branch) is None or ".." in branch:
        raise GitHubClientError("BUNDLE_GITHUB_BRANCH is invalid")
    if not directory or ".." in directory or directory.startswith("/") or "\\" in directory:
        raise GitHubClientError("BUNDLE_GITHUB_DIR is invalid")
    owner, name = repo.split("/", 1)
    return owner, name, branch, directory


def read_token():
    return os.environ.get("BUNDLE_GITHUB_READ_TOKEN", "").strip()


def auth_headers():
    headers = {"Accept": "text/plain"}
    token = read_token()
    if token:
        headers["Authorization"] = "Bearer " + token
    return headers


_INSTALLATION_TOKEN = ""
_INSTALLATION_EXPIRES = 0


def app_directory():
    override = os.environ.get("BUNDLE_GITHUB_APP_DIR", "").strip()
    if override:
        path = Path(override)
        if (path / "private-key.pem").is_file():
            return path
        return None
    here = Path(__file__).resolve().parent
    for path in (here / "github-app", here.parent / "pipeline" / "github-app"):
        if (path / "private-key.pem").is_file():
            return path
    return None


def app_material():
    app_id = os.environ.get("BUNDLE_GITHUB_APP_ID", "").strip()
    key_path = os.environ.get("BUNDLE_GITHUB_APP_PRIVATE_KEY_FILE", "").strip()
    directory = app_directory()
    if directory is not None:
        env_file = directory / "app.env"
        if not app_id and env_file.is_file():
            for line in env_file.read_text(encoding="utf-8").splitlines():
                stripped = line.strip()
                if stripped.startswith("BUNDLE_GITHUB_APP_ID="):
                    app_id = stripped.split("=", 1)[1].strip()
        if not key_path:
            key_path = str(directory / "private-key.pem")
    if not app_id or not key_path or not Path(key_path).is_file():
        return None
    pem = Path(key_path).read_text(encoding="utf-8")
    if "PRIVATE KEY" not in pem:
        raise GitHubClientError("GitHub App private key is unreadable")
    return app_id, pem


def _b64url(raw):
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def app_jwt(app_id, pem):
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import padding

    header = _b64url(json.dumps({"alg": "RS256", "typ": "JWT"}, separators=(",", ":")).encode("utf-8"))
    now = int(time.time())
    body = _b64url(json.dumps(
        {"iat": now - 60, "exp": now + 540, "iss": app_id},
        separators=(",", ":"),
    ).encode("utf-8"))
    signing_input = ("%s.%s" % (header, body)).encode("ascii")
    key = serialization.load_pem_private_key(pem.encode("utf-8"), password=None)
    signature = key.sign(signing_input, padding.PKCS1v15(), hashes.SHA256())
    return "%s.%s" % (signing_input.decode("ascii"), _b64url(signature))


def installation_token():
    global _INSTALLATION_TOKEN, _INSTALLATION_EXPIRES
    if _INSTALLATION_TOKEN and time.time() < _INSTALLATION_EXPIRES - 300:
        return _INSTALLATION_TOKEN
    material = app_material()
    if material is None:
        return ""
    app_id, pem = material
    owner, repo, _ref, _directory = target()
    try:
        token = app_jwt(app_id, pem)
    except Exception as exc:
        raise GitHubClientError("Could not sign the GitHub App request") from exc
    headers = {
        "Authorization": "Bearer " + token,
        "Accept": "application/vnd.github+json",
        "User-Agent": "hwf-failure-bundle",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    try:
        with httpx.Client(timeout=60.0, follow_redirects=False) as client:
            found = client.get(
                "https://api.github.com/repos/%s/%s/installation" % (owner, repo),
                headers=headers,
            )
            if found.status_code != 200:
                raise GitHubClientError(
                    "GitHub App is not installed on %s/%s (HTTP %s)" % (owner, repo, found.status_code)
                )
            installation_id = found.json().get("id")
            minted = client.post(
                "https://api.github.com/app/installations/%s/access_tokens" % installation_id,
                headers=headers,
                json={"repositories": [repo], "permissions": {"contents": "read"}},
            )
    except httpx.HTTPError as exc:
        raise GitHubClientError("Could not reach GitHub: %s" % public_error(exc)) from exc
    if minted.status_code != 201:
        raise GitHubClientError("GitHub refused an installation token (HTTP %s)" % minted.status_code)
    access = str(minted.json().get("token") or "")
    if not access:
        raise GitHubClientError("GitHub returned an empty installation token")
    _INSTALLATION_TOKEN = access
    _INSTALLATION_EXPIRES = time.time() + 3000
    return access


def bearer_token():
    if app_material() is not None:
        return installation_token()
    return read_token()


def public_error(text):
    hidden = str(text)
    for token in (read_token(), _INSTALLATION_TOKEN):
        if token:
            hidden = hidden.replace(token, "[REDACTED]")
    return hidden


def bundle_path(name):
    owner, repo, ref, directory = target()
    if not isinstance(name, str) or _FILE.fullmatch(name) is None:
        raise GitHubClientError("Refused. This server only reads published build bundles.")
    return "/%s/%s/%s/%s/%s" % (owner, repo, ref, directory, name)


def assert_allowed_path(path):
    owner, repo, ref, directory = target()
    prefix = "/%s/%s/%s/%s/" % (owner, repo, ref, directory)
    if not isinstance(path, str) or not path.startswith("/") or ".." in path or "\\" in path:
        raise GitHubClientError("Refused. This server only reads published build bundles.")
    if not path.startswith(prefix) or _FILE.fullmatch(path[len(prefix):]) is None:
        raise GitHubClientError("Refused. This server only reads published build bundles.")


class GitHubClient:
    def __init__(self):
        target()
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
        headers = {}
        token = bearer_token()
        if token:
            headers["Authorization"] = "Bearer " + token
        directory = target()[3]
        try:
            with self._client.stream("GET", path, headers=headers) as response:
                if response.status_code == 404:
                    raise GitHubClientError("GitHub returned HTTP 404 for %s/%s." % (directory, name))
                if response.status_code != 200:
                    raise GitHubClientError("GitHub returned HTTP %s for %s/%s." % (response.status_code, directory, name))
                if "text/html" in response.headers.get("content-type", ""):
                    raise GitHubClientError("GitHub returned HTML for %s/%s." % (directory, name))
                body = bytearray()
                for chunk in response.iter_bytes():
                    body.extend(chunk)
                    if len(body) > MAX_BYTES:
                        del body[:len(body) - MAX_BYTES]
        except httpx.HTTPError as exc:
            raise GitHubClientError("Could not reach GitHub: %s" % public_error(exc)) from exc
        text = body.decode("utf-8", errors="replace")
        self._cache[name] = text
        return text

    def source(self, name):
        owner, repo, ref, directory = target()
        return "https://%s/%s/%s/%s/%s/%s" % (HOST, owner, repo, ref, directory, name)
