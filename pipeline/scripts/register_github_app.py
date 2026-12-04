"""Register a private GitHub App that can read one repository.

Opens the GitHub manifest flow in a browser. After the account owner creates
the app, the private key is written to pipeline/github-app/ and is not printed.
"""

import hmac
import json
import secrets
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import parse_qs, quote
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[2]
APP_DIR = ROOT / "pipeline" / "github-app"
HOST = "127.0.0.1"
PORT = 8765
REDIRECT = "http://127.0.0.1:%s/callback" % PORT
STATE = secrets.token_urlsafe(24)

MANIFEST = {
    "name": "HwF build summaries",
    "url": "https://github.com/pyardley/hwf-build-summaries",
    "hook_attributes": {"url": "https://github.com/pyardley/hwf-build-summaries", "active": False},
    "redirect_url": REDIRECT,
    "public": False,
    "default_permissions": {"contents": "read", "metadata": "read"},
    "request_oauth_on_install": False,
}


def save_app(payload):
    app_id = str(payload.get("id") or "").strip()
    pem = payload.get("pem") or ""
    slug = str(payload.get("slug") or "").strip()
    if not app_id or "PRIVATE KEY" not in pem or not slug:
        raise SystemExit("GitHub did not return an app id and private key")
    APP_DIR.mkdir(parents=True, exist_ok=True)
    (APP_DIR / "private-key.pem").write_text(pem if pem.endswith("\n") else pem + "\n", encoding="utf-8", newline="\n")
    (APP_DIR / "app.env").write_text("BUNDLE_GITHUB_APP_ID=%s\nBUNDLE_GITHUB_APP_SLUG=%s\n" % (app_id, slug), encoding="utf-8", newline="\n")
    print("saved app %s as %s" % (app_id, slug))
    print("install https://github.com/apps/%s/installations/new" % slug)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        return

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path == "/callback":
            query = parse_qs(self.path.split("?", 1)[1] if "?" in self.path else "")
            code = (query.get("code") or [""])[0]
            state = (query.get("state") or [""])[0]
            if not hmac.compare_digest(state, STATE):
                self._text(400, "The callback did not come from the form this script opened.")
                return
            if not code or not code.replace("-", "").replace("_", "").isalnum():
                self._text(400, "GitHub did not return a code.")
                return
            request = Request(
                "https://api.github.com/app-manifests/%s/conversions" % code,
                data=b"",
                method="POST",
                headers={
                    "Accept": "application/vnd.github+json",
                    "User-Agent": "hwf-failure-bundle",
                    "X-GitHub-Api-Version": "2022-11-28",
                },
            )
            try:
                with urlopen(request, timeout=60) as response:
                    payload = json.loads(response.read().decode("utf-8"))
            except HTTPError as exc:
                self._text(502, "GitHub returned HTTP %s while creating the app." % exc.code)
                return
            save_app(payload)
            slug = payload.get("slug")
            self._text(200, "App created. Install it on hwf-build-summaries only: https://github.com/apps/%s/installations/new" % slug)
            self.server.done = True
            return
        body = """<!DOCTYPE html>
<html><body>
<form id="f" action="https://github.com/settings/apps/new?state=%s" method="post">
<input type="hidden" name="manifest">
</form>
<script>
document.querySelector("[name=manifest]").value = %s;
document.getElementById("f").submit();
</script>
</body></html>""" % (quote(STATE), json.dumps(json.dumps(MANIFEST)))
        encoded = body.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def _text(self, status, message):
        encoded = message.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)


def main():
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    server.done = False
    print("open http://%s:%s/" % (HOST, PORT))
    while not server.done:
        server.handle_request()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(1)
