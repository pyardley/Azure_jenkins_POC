"""Sign in once for the MCP container's blob reads.

    docker compose run --rm --entrypoint python mcp /app/blob_login.py

Prints a device code. Sign in at the address shown with an account in
hwf-poc-summary-readers. The token cache and the account record go to
BUNDLE_BLOB_CACHE_DIR (the mcp_auth volume). They hold a refresh token for
Azure Storage only, through the hwf-summaries-mcp app. Delete the volume to
sign out.
"""

import os
import sys

from blob_client import (
    RECORD_FILE,
    SCOPE,
    BlobClient,
    BlobClientError,
    cache_dir,
    persistence,
    tenant_and_client,
)


def main():
    from azure.identity import DeviceCodeCredential

    os.environ["BUNDLE_BLOB_AUTH"] = "device"
    tenant, client_id = tenant_and_client()
    directory = cache_dir()
    directory.mkdir(parents=True, exist_ok=True)

    def prompt(uri, code, _expires):
        print("Open %s and enter %s" % (uri, code), file=sys.stderr, flush=True)

    credential = DeviceCodeCredential(
        client_id=client_id,
        tenant_id=tenant,
        cache_persistence_options=persistence(),
        prompt_callback=prompt,
    )
    from azure.core.exceptions import ClientAuthenticationError

    try:
        record = credential.authenticate(scopes=[SCOPE])
    except ClientAuthenticationError as exc:
        print("Sign-in did not complete: %s" % exc.message, file=sys.stderr)
        return 1
    path = directory / RECORD_FILE
    path.write_text(record.serialize(), encoding="utf-8")
    path.chmod(0o600)
    print("Signed in as %s." % record.username, file=sys.stderr)

    reader = BlobClient()
    try:
        reader.get_text("README.md")
    except BlobClientError as exc:
        print("Signed in, but the listing failed: %s" % exc, file=sys.stderr)
        return 1
    finally:
        reader.close()
    print("The build-summaries listing is readable.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
