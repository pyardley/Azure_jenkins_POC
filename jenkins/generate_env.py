"""Fill the local Jenkins passwords and API tokens in .env with random values.

Creates .env from .env.example when it is missing. Only keys that are empty or
still hold a published example value are replaced. Values are never printed.
Restart the controller afterwards: docker compose up -d jenkins
"""

import secrets
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENV = ROOT / ".env"
EXAMPLE = ROOT / ".env.example"

EXAMPLES = {
    "",
    "change-me",
    "admin-local-only",
    "reader-ui-local-only",
    "seed-ui-local-only",
    "11" + "a" * 32,
    "11" + "b" * 32,
}
PASSWORDS = ("JENKINS_ADMIN_PASSWORD", "MCP_READER_PASSWORD", "SEED_BUILDER_PASSWORD")
TOKENS = ("MCP_READER_API_TOKEN", "SEED_API_TOKEN")


def fresh(name):
    if name in TOKENS:
        return "11" + secrets.token_hex(16)
    return secrets.token_urlsafe(24)


def main():
    source = ENV if ENV.is_file() else EXAMPLE
    lines = source.read_text(encoding="utf-8").splitlines()
    seen = set()
    changed = []
    output = []
    for line in lines:
        key, sep, value = line.partition("=")
        name = key.strip()
        if sep and name in PASSWORDS + TOKENS and not line.lstrip().startswith("#"):
            seen.add(name)
            if value.strip() in EXAMPLES:
                line = "%s=%s" % (name, fresh(name))
                changed.append(name)
        output.append(line)
    for name in PASSWORDS + TOKENS:
        if name not in seen:
            output.append("%s=%s" % (name, fresh(name)))
            changed.append(name)
    ENV.write_text("\n".join(output) + "\n", encoding="utf-8", newline="\n")
    if changed:
        print("set " + ", ".join(changed))
        print("restart the controller: docker compose up -d jenkins")
    else:
        print("no example values left in .env")


if __name__ == "__main__":
    main()
