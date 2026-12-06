"""Publish one build-summary.txt to a GitHub repository or an Azure blob container.

Publishing is off unless PUBLISH_FAILURE_BUNDLE is true. BUNDLE_STORE picks
the store: github (the default) or azure-blob. Settings come from the
environment, then from pipeline/bundle-target.env.

github: BUNDLE_GITHUB_REPO, BUNDLE_GITHUB_BRANCH, and BUNDLE_GITHUB_DIR. The
token is BUNDLE_GITHUB_TOKEN and is never printed.

azure-blob: BUNDLE_BLOB_ACCOUNT, BUNDLE_BLOB_CONTAINER, and BUNDLE_BLOB_DIR.
On Azure the agent posts the summary to PUBLISH_URL. That process, not the
build container, reads a storage token from IMDS. The post step supplies
PUBLISH_TOKEN. Result and FAILURE_MODE go in blob metadata instead of a README
index, so concurrent builds do not race to rewrite one file.
"""

import argparse
import base64
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

API = "https://api.github.com"
REPO_PATTERN = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
REF_PATTERN = re.compile(r"^[A-Za-z0-9_./-]+$")
STORES = ("github", "azure-blob")
ACCOUNT_PATTERN = re.compile(r"^[a-z0-9]{3,24}$")
CONTAINER_PATTERN = re.compile(r"^[a-z0-9](?!.*--)[a-z0-9-]{1,61}[a-z0-9]$")
DIR_PATTERN = re.compile(r"^[A-Za-z0-9_.-]+(/[A-Za-z0-9_.-]+)*$")
METADATA_PATTERN = re.compile(r"[^A-Za-z0-9_.-]")
IMDS_TOKEN = (
    "http://169.254.169.254/metadata/identity/oauth2/token"
    "?api-version=2018-02-01&resource=https%3A%2F%2Fstorage.azure.com%2F"
)
BLOB_API_VERSION = "2023-11-03"


def load_target_file():
    path = Path(__file__).resolve().parent.parent / "bundle-target.env"
    values = {}
    if not path.is_file():
        return values
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        values[key.strip()] = value.strip()
    return values


def setting(values, name, default=""):
    env = os.environ.get(name)
    if env is not None and env.strip() != "":
        return env.strip()
    if values.get(name, "").strip() != "":
        return values[name].strip()
    return default


def enabled(value):
    return value.strip().lower() in ("1", "true", "yes")


def request(method, url, token, payload=None):
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "hwf-failure-bundle",
    }
    if token:
        headers["Authorization"] = "Bearer " + token
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=60) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()


def failure_mode_of(text):
    for line in text.splitlines():
        if line.startswith("failure_mode:"):
            return line.split(":", 1)[1].strip() or "unknown"
    return "unknown"


def result_of(text):
    for line in text.splitlines():
        if line.startswith("result:"):
            return line.split(":", 1)[1].strip() or "unknown"
    return "unknown"


def upsert(repo, branch, path, content, token, message):
    encoded = base64.b64encode(content.encode("utf-8")).decode("ascii")
    url = "%s/repos/%s/contents/%s?ref=%s" % (API, repo, path, branch)
    status, body = request("GET", url, token)
    sha = None
    if status == 200:
        sha = json.loads(body.decode("utf-8")).get("sha")
    elif status != 404:
        sys.exit("GitHub returned HTTP %s reading %s" % (status, path))
    payload = {"message": message, "content": encoded, "branch": branch}
    if sha:
        payload["sha"] = sha
    put_url = "%s/repos/%s/contents/%s" % (API, repo, path)
    status, body = request("PUT", put_url, token, payload)
    if status not in (200, 201):
        sys.exit("GitHub returned HTTP %s writing %s" % (status, path))


def update_index(repo, branch, directory, build_number, summary, token):
    path = directory + "/README.md"
    url = "%s/repos/%s/contents/%s?ref=%s" % (API, repo, path, branch)
    status, body = request("GET", url, token)
    if status == 200:
        payload = json.loads(body.decode("utf-8"))
        current = base64.b64decode(payload.get("content") or "").decode("utf-8", errors="replace")
    elif status == 404:
        current = "\n".join([
            "# Failure bundles",
            "",
            "Redacted build summaries. GitHub can serve these files without a Jenkins login.",
            "",
            "| Build | Result | Mode | File |",
            "| :--- | :--- | :--- | :--- |",
            "",
        ])
    else:
        sys.exit("GitHub returned HTTP %s reading %s" % (status, path))
    name = "build-%s.txt" % build_number
    row = "| %s | %s | `%s` | [%s](%s) |" % (build_number, result_of(summary), failure_mode_of(summary), name, name)
    lines = [line for line in current.splitlines() if not line.startswith("| %s |" % build_number)]
    inserted = False
    rewritten = []
    for line in lines:
        rewritten.append(line)
        if (not inserted) and line.startswith("| :---"):
            rewritten.append(row)
            inserted = True
    if not inserted:
        rewritten.append(row)
    upsert(repo, branch, path, "\n".join(rewritten).rstrip() + "\n", token, "Record failure bundle %s" % build_number)


def store_of(values):
    store = setting(values, "BUNDLE_STORE", "github").lower()
    if store not in STORES:
        sys.exit("BUNDLE_STORE must be github or azure-blob")
    return store


def blob_target(values):
    account = setting(values, "BUNDLE_BLOB_ACCOUNT")
    container = setting(values, "BUNDLE_BLOB_CONTAINER", "build-summaries")
    directory = setting(values, "BUNDLE_BLOB_DIR", "HwF/publicapp").strip("/")
    if ACCOUNT_PATTERN.fullmatch(account) is None:
        sys.exit("BUNDLE_BLOB_ACCOUNT must be 3 to 24 lowercase letters and digits")
    if CONTAINER_PATTERN.fullmatch(container) is None:
        sys.exit("BUNDLE_BLOB_CONTAINER is invalid")
    if DIR_PATTERN.fullmatch(directory) is None or ".." in directory.split("/"):
        sys.exit("BUNDLE_BLOB_DIR is invalid")
    return account, container, directory


def imds_token():
    req = urllib.request.Request(IMDS_TOKEN, headers={"Metadata": "true"})
    try:
        with urllib.request.urlopen(req, timeout=30) as response:
            token = json.loads(response.read().decode("utf-8")).get("access_token") or ""
    except (urllib.error.URLError, ValueError) as exc:
        sys.exit("Could not get a storage token from the managed identity: %s" % type(exc).__name__)
    if not token:
        sys.exit("The managed identity returned an empty storage token")
    return token


def metadata_value(value):
    return METADATA_PATTERN.sub("_", value)[:64] or "unknown"


def publish_via(values, summary, build_number):
    url = setting(values, "PUBLISH_URL")
    if not url:
        publish_blob(values, summary, build_number)
        return
    token = setting(values, "PUBLISH_TOKEN")
    if not token:
        sys.exit("PUBLISH_TOKEN is missing")
    account, _container, directory = blob_target(values)
    payload = json.dumps({
        "build_number": build_number,
        "directory": directory,
        "summary": summary,
    }).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=payload,
        headers={"Content-Type": "application/json", "X-Publish-Token": token},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=90) as response:
            status = response.status
            body = response.read().decode("utf-8", errors="replace").strip()
    except urllib.error.HTTPError as exc:
        sys.exit("Publisher returned HTTP %s" % exc.code)
    except urllib.error.URLError as exc:
        sys.exit("Could not reach the publisher: %s" % type(exc).__name__)
    if status != 200:
        sys.exit("Publisher returned HTTP %s" % status)
    print(body or "published to %s" % account)


def publish_blob(values, summary, build_number):
    account, container, directory = blob_target(values)
    name = "%s/build-%s.txt" % (directory, build_number)
    url = "https://%s.blob.core.windows.net/%s/%s" % (account, container, name)
    headers = {
        "Authorization": "Bearer " + imds_token(),
        "x-ms-version": BLOB_API_VERSION,
        "x-ms-blob-type": "BlockBlob",
        "x-ms-blob-content-type": "text/plain; charset=utf-8",
        "x-ms-meta-result": metadata_value(result_of(summary)),
        "x-ms-meta-failure_mode": metadata_value(failure_mode_of(summary)),
        "Content-Type": "text/plain; charset=utf-8",
    }
    req = urllib.request.Request(url, data=summary.encode("utf-8"), headers=headers, method="PUT")
    try:
        with urllib.request.urlopen(req, timeout=60) as response:
            status = response.status
    except urllib.error.HTTPError as exc:
        status = exc.code
    except urllib.error.URLError as exc:
        sys.exit("Could not reach %s.blob.core.windows.net: %s" % (account, type(exc).__name__))
    if status != 201:
        sys.exit("Blob Storage returned HTTP %s writing %s/%s" % (status, container, name))
    print("published %s/%s to %s" % (container, name, account))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--file")
    parser.add_argument("--build-number")
    parser.add_argument("--print-store", action="store_true", help="print github or azure-blob and exit")
    args = parser.parse_args()
    values = load_target_file()
    store = store_of(values)
    if args.print_store:
        print(store)
        return
    if not args.file or not args.build_number:
        parser.error("--file and --build-number are required")
    if not enabled(setting(values, "PUBLISH_FAILURE_BUNDLE", "false")):
        print("Publishing is off. The bundle stays a Jenkins artifact.")
        return
    if store == "azure-blob":
        if not re.fullmatch(r"[1-9]\d*", args.build_number):
            sys.exit("--build-number must be a positive integer")
        publish_via(values, Path(args.file).read_text(encoding="utf-8"), args.build_number)
        return
    repo = setting(values, "BUNDLE_GITHUB_REPO")
    branch = setting(values, "BUNDLE_GITHUB_BRANCH", "main")
    directory = setting(values, "BUNDLE_GITHUB_DIR", "bundles").strip("/")
    token = setting(values, "BUNDLE_GITHUB_TOKEN")
    if REPO_PATTERN.fullmatch(repo) is None:
        sys.exit("BUNDLE_GITHUB_REPO must be owner/name")
    if REF_PATTERN.fullmatch(branch) is None or ".." in branch:
        sys.exit("BUNDLE_GITHUB_BRANCH is invalid")
    if not directory or ".." in directory or directory.startswith("/"):
        sys.exit("BUNDLE_GITHUB_DIR is invalid")
    if not token:
        sys.exit("BUNDLE_GITHUB_TOKEN is missing")
    summary = Path(args.file).read_text(encoding="utf-8")
    bundle_path = "%s/build-%s.txt" % (directory, args.build_number)
    upsert(repo, branch, bundle_path, summary, token, "Record failure bundle %s" % args.build_number)
    update_index(repo, branch, directory, args.build_number, summary, token)
    print("published %s to %s (%s)" % (bundle_path, repo, branch))


if __name__ == "__main__":
    main()
