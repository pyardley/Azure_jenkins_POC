"""Blob allow-list, listing, and sign-in checks. No Azure connection."""

import os
import tempfile

import blob_client
from blob_client import (
    BlobClient,
    BlobClientError,
    assert_allowed_path,
    blob_path,
    index_markdown,
    parse_listing,
    target,
)
from bundle import index_rows

os.environ.update({
    "BUNDLE_BLOB_ACCOUNT": "hwfpocpysa",
    "BUNDLE_BLOB_CONTAINER": "build-summaries",
    "BUNDLE_BLOB_DIR": "HwF/publicapp",
})


def refuses(path):
    try:
        assert_allowed_path(path)
    except BlobClientError:
        return
    raise SystemExit("allowed " + path)


def rejects_setting(name, value):
    old = os.environ[name]
    os.environ[name] = value
    try:
        target()
    except BlobClientError:
        return
    finally:
        os.environ[name] = old
    raise SystemExit("accepted %s=%s" % (name, value))


prefix = "/build-summaries/HwF/publicapp/"
assert blob_path("README.md") == prefix + "README.md"
assert_allowed_path(blob_path("README.md"))
assert_allowed_path(blob_path("build-10.txt"))

refuses("/build-summaries")
refuses("/build-summaries?restype=container&comp=list")
refuses(prefix + "../secret.txt")
refuses(prefix + "build-0.txt")
refuses(prefix + "build-10.txt?comp=metadata")
refuses(prefix + "sub/build-10.txt")
refuses("/build-summaries/HwF/staffapp/build-10.txt")
refuses("/other/HwF/publicapp/build-10.txt")
refuses(prefix.lstrip("/") + "README.md")
for name in ("../build-1.txt", "build-1.txt/../x", ".env", "build-01.txt", None):
    try:
        blob_path(name)
    except BlobClientError:
        continue
    raise SystemExit("blob_path accepted %r" % name)

rejects_setting("BUNDLE_BLOB_ACCOUNT", "Has-Caps")
rejects_setting("BUNDLE_BLOB_CONTAINER", "a--b")
rejects_setting("BUNDLE_BLOB_DIR", "HwF/../secret")
rejects_setting("BUNDLE_BLOB_DIR", "HwF/public app")

LISTING = b"""<?xml version="1.0" encoding="utf-8"?>
<EnumerationResults ServiceEndpoint="https://hwfpocpysa.blob.core.windows.net/" ContainerName="build-summaries">
  <Blobs>
    <Blob><Name>HwF/publicapp/build-2.txt</Name><Metadata><result>SUCCESS</result><failure_mode>none</failure_mode></Metadata></Blob>
    <Blob><Name>HwF/publicapp/build-10.txt</Name><Metadata><result>FAILURE</result><failure_mode>compile_error</failure_mode></Metadata></Blob>
    <Blob><Name>HwF/publicapp/build-11.txt</Name><Metadata><result>FAILURE | x</result><failure_mode>`bad`</failure_mode></Metadata></Blob>
    <Blob><Name>HwF/publicapp/build-12.txt</Name></Blob>
    <Blob><Name>HwF/publicapp/notes.txt</Name></Blob>
    <Blob><Name>HwF/publicapp/sub/build-3.txt</Name></Blob>
  </Blobs>
  <NextMarker>page2</NextMarker>
</EnumerationResults>"""

entries, marker = parse_listing(LISTING, "HwF/publicapp")
assert marker == "page2", marker
assert sorted(entries) == [
    (2, "SUCCESS", "none"),
    (10, "FAILURE", "compile_error"),
    (11, "unknown", "unknown"),
    (12, "unknown", "unknown"),
], entries
rows = index_rows(index_markdown(entries))
assert [row[0] for row in rows] == [12, 11, 10, 2], rows
assert rows[2][1:3] == ("FAILURE", "compile_error"), rows[2]

os.environ["BUNDLE_BLOB_AUTH"] = "sas"
try:
    blob_client.auth_mode()
except BlobClientError:
    pass
else:
    raise SystemExit("accepted BUNDLE_BLOB_AUTH=sas")

os.environ["BUNDLE_BLOB_AUTH"] = "device"
os.environ["BUNDLE_BLOB_TENANT_ID"] = "40ca3008-86ad-44cf-9e3b-17fba15e3d43"
os.environ["BUNDLE_BLOB_CLIENT_ID"] = "not-a-guid"
try:
    blob_client.tenant_and_client()
except BlobClientError:
    pass
else:
    raise SystemExit("accepted a malformed client ID")

os.environ["BUNDLE_BLOB_CLIENT_ID"] = "11111111-2222-3333-4444-555555555555"
empty_cache = tempfile.mkdtemp()
os.environ["BUNDLE_BLOB_CACHE_DIR"] = empty_cache
try:
    reader = BlobClient()
    try:
        reader.get_text("README.md")
    except BlobClientError as exc:
        if "blob_login.py" not in str(exc):
            raise SystemExit("no sign-in hint: %s" % exc)
    else:
        raise SystemExit("read without a sign-in record")
    try:
        reader.get_text("../.env")
    except BlobClientError:
        pass
    else:
        raise SystemExit("get_text accepted ../.env")
    reader.close()
finally:
    os.rmdir(empty_cache)
    for name in ("BUNDLE_BLOB_AUTH", "BUNDLE_BLOB_CACHE_DIR", "BUNDLE_BLOB_CLIENT_ID", "BUNDLE_BLOB_TENANT_ID"):
        os.environ.pop(name, None)

print("blob path checks passed")
