"""Blob backend checks. No Azure: IMDS and Blob Storage are stubbed."""

import io
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

import publish_bundle

SUMMARY = "# Jenkins build\nbuild: 7\nresult: FAILURE\nfailure_mode: missing config!\n"


class Response(io.BytesIO):
    def __init__(self, status, body=b""):
        super().__init__(body)
        self.status = status

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def main():
    # The machine may already export bundle settings. This test supplies its own.
    for name in list(os.environ):
        if name.startswith("BUNDLE_") or name.startswith("PUBLISH_"):
            os.environ.pop(name, None)
    calls = []

    def fake_urlopen(req, timeout=0):
        calls.append(req)
        if req.full_url.startswith("http://169.254.169.254/"):
            return Response(200, json.dumps({"access_token": "imds-token"}).encode("utf-8"))
        if req.full_url.startswith("http://publisher"):
            return Response(200, b"published\n")
        return Response(201)

    publish_bundle.urllib.request.urlopen = fake_urlopen
    values = {
        "BUNDLE_BLOB_ACCOUNT": "hwfpocpysa",
        "BUNDLE_BLOB_CONTAINER": "build-summaries",
        "BUNDLE_BLOB_DIR": "HwF/publicapp",
    }
    publish_bundle.publish_blob(values, SUMMARY, "7")

    imds, put = calls
    assert imds.get_header("Metadata") == "true", "IMDS call lacked Metadata: true"
    assert "resource=https%3A%2F%2Fstorage.azure.com%2F" in imds.full_url, imds.full_url
    assert put.get_method() == "PUT"
    assert put.full_url == "https://hwfpocpysa.blob.core.windows.net/build-summaries/HwF/publicapp/build-7.txt", put.full_url
    assert put.get_header("Authorization") == "Bearer imds-token"
    assert put.get_header("X-ms-blob-type") == "BlockBlob"
    assert put.get_header("X-ms-meta-result") == "FAILURE"
    assert put.get_header("X-ms-meta-failure_mode") == "missing_config_", put.get_header("X-ms-meta-failure_mode")
    assert put.data == SUMMARY.encode("utf-8")

    for key, bad in (
        ("BUNDLE_BLOB_ACCOUNT", "Not-Valid"),
        ("BUNDLE_BLOB_CONTAINER", "a--b"),
        ("BUNDLE_BLOB_DIR", "HwF/../secret"),
    ):
        broken = dict(values, **{key: bad})
        try:
            publish_bundle.blob_target(broken)
        except SystemExit:
            continue
        raise SystemExit("accepted %s=%s" % (key, bad))

    env = dict(os.environ, BUNDLE_STORE="azure-blob")
    printed = subprocess.run(
        [sys.executable, str(ROOT / "publish_bundle.py"), "--print-store"],
        env=env, capture_output=True, text=True, check=True,
    ).stdout.strip()
    assert printed == "azure-blob", printed
    env["BUNDLE_STORE"] = "s3"
    refused = subprocess.run(
        [sys.executable, str(ROOT / "publish_bundle.py"), "--print-store"],
        env=env, capture_output=True, text=True,
    )
    assert refused.returncode != 0, "accepted BUNDLE_STORE=s3"

    # Close the file before another process opens it. Windows keeps the
    # handle exclusive until close, so a with-block that overlaps the
    # subprocess fails there.
    handle = tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".txt", delete=False)
    handle.write(SUMMARY)
    handle.close()
    try:
        env = dict(os.environ, BUNDLE_STORE="azure-blob", PUBLISH_FAILURE_BUNDLE="false")
        off = subprocess.run(
            [sys.executable, str(ROOT / "publish_bundle.py"), "--file", handle.name, "--build-number", "7"],
            env=env, capture_output=True, text=True, check=True,
        ).stdout
        assert "Publishing is off" in off, off
    finally:
        os.unlink(handle.name)

    calls.clear()
    os.environ["PUBLISH_URL"] = "http://publisher:8090/publish"
    os.environ.pop("PUBLISH_TOKEN", None)
    try:
        publish_bundle.publish_via(values, SUMMARY, "7")
    except SystemExit as exc:
        assert "PUBLISH_TOKEN" in str(exc), exc
    else:
        raise SystemExit("published without a token")
    assert calls == [], "a missing token still called the publisher"

    os.environ["PUBLISH_TOKEN"] = "token-value"
    try:
        publish_bundle.publish_via(values, SUMMARY, "7")
    finally:
        os.environ.pop("PUBLISH_URL", None)
        os.environ.pop("PUBLISH_TOKEN", None)
    assert len(calls) == 1, calls
    assert calls[0].full_url == "http://publisher:8090/publish"
    assert calls[0].get_header("X-publish-token") == "token-value"
    assert not calls[0].full_url.startswith("http://169.254.169.254/")
    body = json.loads(calls[0].data.decode("utf-8"))
    assert body["build_number"] == "7", body
    assert body["directory"] == "HwF/publicapp", body

    print("publish_bundle checks passed")


if __name__ == "__main__":
    main()
