"""Upload one summary with the VM identity.

Build containers cannot reach the instance metadata service. The post step
sends the summary here, and this process asks IMDS for a storage token.
It requests no other Azure resource. A request without PUBLISH_TOKEN is refused.
"""

import hmac
import json
import os
import re
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import publish_bundle

MAX_BODY = 2_000_000
ALLOWED_DIRS = ("HwF/publicapp", "HwF/staffapp")


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        if self.path.split("?", 1)[0] != "/publish":
            self.send_error(404)
            return
        expected = os.environ.get("PUBLISH_TOKEN", "")
        given = self.headers.get("X-Publish-Token", "")
        if not expected or not hmac.compare_digest(given, expected):
            self.send_error(401)
            return
        length = int(self.headers.get("Content-Length", "0") or "0")
        if length < 1 or length > MAX_BODY:
            self.send_error(413)
            return
        try:
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
            number = str(payload["build_number"])
            summary = payload["summary"]
            directory = str(payload.get("directory") or "HwF/publicapp")
        except (ValueError, KeyError, TypeError, UnicodeError):
            self.send_error(400)
            return
        if re.fullmatch(r"[1-9]\d*", number) is None:
            self.send_error(400)
            return
        if not isinstance(summary, str) or not summary.strip() or directory not in ALLOWED_DIRS:
            self.send_error(400)
            return
        os.environ["BUNDLE_BLOB_DIR"] = directory
        try:
            publish_bundle.publish_blob(publish_bundle.load_target_file(), summary, number)
        except SystemExit as exc:
            body = (str(exc) or "publish failed").encode("utf-8")
            self.send_response(502)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        body = b"published\n"
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):
        sys.stderr.write("%s %s\n" % (self.command, self.path.split("?", 1)[0]))


def main():
    if not os.environ.get("PUBLISH_TOKEN"):
        raise SystemExit("PUBLISH_TOKEN is missing")
    ThreadingHTTPServer(("0.0.0.0", 8090), Handler).serve_forever()


if __name__ == "__main__":
    main()
