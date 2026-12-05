"""Read-only client for the build summaries in one Azure blob container.

BUNDLE_BLOB_ACCOUNT, BUNDLE_BLOB_CONTAINER, and BUNDLE_BLOB_DIR come from the
environment when set, and otherwise from bundle-target.env. They are the same
names publish_bundle.py writes with.

The token is the developer's own Entra sign-in, for Azure Storage only. No
account key or SAS is used. Storage Blob Data Reader on the container, given
to hwf-poc-summary-readers, decides who can read.

BUNDLE_BLOB_AUTH picks where the sign-in comes from:
- cli (default): `az login` on the host.
- device: the MCP container. blob_login.py signs in once with a device code
  through the hwf-summaries-mcp app (BUNDLE_BLOB_CLIENT_ID) and caches the
  result under BUNDLE_BLOB_CACHE_DIR. This client never prompts, because the
  MCP's stdout is the protocol channel.

The same file allow-list as GitHubClient applies: README.md and
build-<n>.txt. README.md is built from List Blobs with metadata, so
index_rows in bundle.py reads it unchanged.
"""

import os
import re
import time
from pathlib import Path
from xml.etree import ElementTree

import httpx

from github_client import GitHubClientError, load_target_file, setting


class BlobClientError(GitHubClientError):
    pass


SCOPE = "https://storage.azure.com/.default"
API_VERSION = "2023-11-03"
MAX_BYTES = 2_000_000
MAX_LIST_PAGES = 20
CACHE_NAME = "hwf-summaries-mcp"
RECORD_FILE = "auth-record.json"
REFUSED = "Refused. This server only reads published build bundles."
LOGIN_HINT = "Not signed in. Run: docker compose run --rm --entrypoint python mcp /app/blob_login.py"

_ACCOUNT = re.compile(r"^[a-z0-9]{3,24}$")
_CONTAINER = re.compile(r"^[a-z0-9](?!.*--)[a-z0-9-]{1,61}[a-z0-9]$")
_DIR = re.compile(r"^[A-Za-z0-9_.-]+(/[A-Za-z0-9_.-]+)*$")
_GUID = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
_FILE = re.compile(r"README\.md|build-[1-9]\d*\.txt")
_BUILD = re.compile(r"build-([1-9]\d*)\.txt")
_META = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")


def target():
    values = load_target_file()
    account = setting(values, "BUNDLE_BLOB_ACCOUNT")
    container = setting(values, "BUNDLE_BLOB_CONTAINER", "build-summaries")
    directory = setting(values, "BUNDLE_BLOB_DIR", "HwF/publicapp").strip("/")
    if _ACCOUNT.fullmatch(account) is None:
        raise BlobClientError("BUNDLE_BLOB_ACCOUNT must be 3 to 24 lowercase letters and digits")
    if _CONTAINER.fullmatch(container) is None:
        raise BlobClientError("BUNDLE_BLOB_CONTAINER is invalid")
    if _DIR.fullmatch(directory) is None or ".." in directory.split("/"):
        raise BlobClientError("BUNDLE_BLOB_DIR is invalid")
    return account, container, directory


def blob_path(name):
    _account, container, directory = target()
    if not isinstance(name, str) or _FILE.fullmatch(name) is None:
        raise BlobClientError(REFUSED)
    return "/%s/%s/%s" % (container, directory, name)


def assert_allowed_path(path):
    _account, container, directory = target()
    prefix = "/%s/%s/" % (container, directory)
    if not isinstance(path, str) or ".." in path or "\\" in path or "?" in path or "#" in path:
        raise BlobClientError(REFUSED)
    if not path.startswith(prefix) or _FILE.fullmatch(path[len(prefix):]) is None:
        raise BlobClientError(REFUSED)


def auth_mode():
    mode = setting(load_target_file(), "BUNDLE_BLOB_AUTH", "cli").lower()
    if mode not in ("cli", "device"):
        raise BlobClientError("BUNDLE_BLOB_AUTH must be cli or device")
    return mode


def tenant_and_client():
    values = load_target_file()
    tenant = setting(values, "BUNDLE_BLOB_TENANT_ID")
    client_id = setting(values, "BUNDLE_BLOB_CLIENT_ID")
    if _GUID.fullmatch(tenant) is None:
        raise BlobClientError("BUNDLE_BLOB_TENANT_ID must be the tenant GUID")
    if _GUID.fullmatch(client_id) is None:
        raise BlobClientError("BUNDLE_BLOB_CLIENT_ID must be the hwf-summaries-mcp client ID")
    return tenant, client_id


def cache_dir():
    override = os.environ.get("BUNDLE_BLOB_CACHE_DIR", "").strip()
    return Path(override) if override else Path.home() / ".hwf-summaries-mcp"


def persistence():
    from azure.identity import TokenCachePersistenceOptions

    return TokenCachePersistenceOptions(name=CACHE_NAME, allow_unencrypted_storage=True)


def credential():
    if auth_mode() == "cli":
        from azure.identity import AzureCliCredential

        tenant = setting(load_target_file(), "BUNDLE_BLOB_TENANT_ID")
        return AzureCliCredential(tenant_id=tenant if _GUID.fullmatch(tenant) else None)

    from azure.identity import AuthenticationRecord, DeviceCodeCredential

    tenant, client_id = tenant_and_client()
    record_file = cache_dir() / RECORD_FILE
    if not record_file.is_file():
        raise BlobClientError(LOGIN_HINT)
    record = AuthenticationRecord.deserialize(record_file.read_text(encoding="utf-8"))
    return DeviceCodeCredential(
        client_id=client_id,
        tenant_id=tenant,
        authentication_record=record,
        cache_persistence_options=persistence(),
        disable_automatic_authentication=True,
    )


def index_markdown(entries):
    """entries: (number, result, failure_mode). Newest first, as the GitHub README is."""
    lines = [
        "# Failure bundles",
        "",
        "Built from blob metadata in the build-summaries container.",
        "",
        "| Build | Result | Mode | File |",
        "| :--- | :--- | :--- | :--- |",
    ]
    for number, result, mode in sorted(entries, key=lambda row: row[0], reverse=True):
        name = "build-%s.txt" % number
        lines.append("| %s | %s | `%s` | %s |" % (number, result, mode, name))
    return "\n".join(lines) + "\n"


def parse_listing(xml_bytes, directory):
    """Return (entries, next_marker) from one List Blobs response."""
    try:
        root = ElementTree.fromstring(xml_bytes)
    except ElementTree.ParseError as exc:
        raise BlobClientError("Blob Storage returned an unreadable listing") from exc
    prefix = directory + "/"
    entries = []
    for blob in root.iter("Blob"):
        name = blob.findtext("Name") or ""
        if not name.startswith(prefix):
            continue
        match = _BUILD.fullmatch(name[len(prefix):])
        if match is None:
            continue
        found = blob.find("Metadata")
        children = list(found) if found is not None else []
        metadata = {child.tag.lower(): (child.text or "") for child in children}
        result = metadata.get("result", "")
        mode = metadata.get("failure_mode", "")
        entries.append((
            int(match.group(1)),
            result if _META.fullmatch(result) else "unknown",
            mode if _META.fullmatch(mode) else "unknown",
        ))
    return entries, (root.findtext("NextMarker") or "")


class BlobClient:
    def __init__(self):
        self._account, self._container, self._directory = target()
        self._cache = {}
        self._credential = None
        self._token = ""
        self._expires = 0
        self._client = httpx.Client(
            base_url="https://%s.blob.core.windows.net" % self._account,
            timeout=60.0,
            follow_redirects=False,
        )

    def close(self):
        self._client.close()

    def _bearer(self):
        if self._token and time.time() < self._expires - 300:
            return self._token
        if self._credential is None:
            self._credential = credential()
        try:
            access = self._credential.get_token(SCOPE)
        except BlobClientError:
            raise
        except Exception as exc:
            name = type(exc).__name__
            if name == "AuthenticationRequiredError":
                raise BlobClientError(LOGIN_HINT) from exc
            if auth_mode() == "cli":
                raise BlobClientError("Could not get a storage token from az login (%s). Run az login." % name) from exc
            raise BlobClientError("Could not get a storage token (%s). %s" % (name, LOGIN_HINT)) from exc
        self._token = access.token
        self._expires = access.expires_on
        return self._token

    def _headers(self):
        return {"Authorization": "Bearer " + self._bearer(), "x-ms-version": API_VERSION}

    def _refusal(self, status, what):
        if status == 403:
            return BlobClientError(
                "Blob Storage returned HTTP 403 for %s. Reading needs Storage Blob Data Reader "
                "on the container, through hwf-poc-summary-readers." % what
            )
        return BlobClientError("Blob Storage returned HTTP %s for %s." % (status, what))

    def _index(self):
        entries = []
        marker = ""
        for _page in range(MAX_LIST_PAGES):
            params = {
                "restype": "container",
                "comp": "list",
                "prefix": self._directory + "/",
                "include": "metadata",
                "maxresults": "5000",
            }
            if marker:
                params["marker"] = marker
            try:
                response = self._client.get("/%s" % self._container, params=params, headers=self._headers())
            except httpx.HTTPError as exc:
                raise BlobClientError("Could not reach Blob Storage: %s" % type(exc).__name__) from exc
            if response.status_code != 200:
                raise self._refusal(response.status_code, "the %s listing" % self._directory)
            page, marker = parse_listing(response.content, self._directory)
            entries.extend(page)
            if not marker:
                break
        return index_markdown(entries)

    def _download(self, name):
        path = blob_path(name)
        assert_allowed_path(path)
        what = "%s/%s" % (self._directory, name)
        try:
            with self._client.stream("GET", path, headers=self._headers()) as response:
                if response.status_code == 404:
                    raise BlobClientError("Blob Storage returned HTTP 404 for %s." % what)
                if response.status_code != 200:
                    raise self._refusal(response.status_code, what)
                body = bytearray()
                for chunk in response.iter_bytes():
                    body.extend(chunk)
                    if len(body) > MAX_BYTES:
                        del body[:len(body) - MAX_BYTES]
        except httpx.HTTPError as exc:
            raise BlobClientError("Could not reach Blob Storage: %s" % type(exc).__name__) from exc
        return body.decode("utf-8", errors="replace")

    def get_text(self, name):
        if not isinstance(name, str) or _FILE.fullmatch(name) is None:
            raise BlobClientError(REFUSED)
        if name in self._cache:
            return self._cache[name]
        text = self._index() if name == "README.md" else self._download(name)
        if name != "README.md":
            self._cache[name] = text
        return text

    def source(self, name):
        return "https://%s.blob.core.windows.net%s" % (self._account, blob_path(name))
