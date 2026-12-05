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
    calls = []

    def fake_urlopen(req, timeout=0):
        calls.append(req)
        if req.full_url.startswith("http://169.254.169.254/"):
            return Response(200, json.dumps({"access_token": "imds-token"}).encode("utf-8"))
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

    with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".txt", delete=False) as handle:
        handle.write(SUMMARY)
    try:
        env = dict(os.environ, BUNDLE_STORE="azure-blob", PUBLISH_FAILURE_BUNDLE="false")
        off = subprocess.run(
            [sys.executable, str(ROOT / "publish_bundle.py"), "--file", handle.name, "--build-number", "7"],
            env=env, capture_output=True, text=True, check=True,
        ).stdout
        assert "Publishing is off" in off, off
    finally:
        os.unlink(handle.name)

    print("publish_bundle checks passed")


if __name__ == "__main__":
    main()
