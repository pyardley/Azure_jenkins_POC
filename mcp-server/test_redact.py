"""Redaction checks. Run inside the MCP image build."""

from redact import clean_console, redact

DECOY = "AKIA-DECOY-DO-NOT-LEAK"
FIXTURE_TOKEN = "this_very_secret_token"


def expect(actual, needle, forbidden=None):
    if needle not in actual:
        raise SystemExit("missing %r in %r" % (needle, actual))
    if forbidden and forbidden in actual:
        raise SystemExit("still present %r in %r" % (forbidden, actual))


sample = "startup debug credential=" + DECOY + " and password=hunter2 and api_token=abc Bearer tok_123"
masked = redact(sample)
expect(masked, "[REDACTED]", DECOY)
expect(masked, "password=[REDACTED]", "hunter2")
expect(masked, "api_token=[REDACTED]", "abc")
if "tok_123" in masked or "Bearer tok_123" in masked:
    raise SystemExit(masked)

aws = redact("key AKIAIOSFODNN7EXAMPLE leaked")
expect(aws, "[REDACTED]", "AKIAIOSFODNN7EXAMPLE")

token = "11bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
hidden = redact("value " + token)
expect(hidden, "[REDACTED]", token)

url = redact("DATABASE_URL=postgres://hwf:hwf-secret-password@postgres:5432/hwf_test")
expect(url, "postgres://hwf:[REDACTED]@postgres:5432/hwf_test", "hwf-secret-password")

github = redact("token ghp_abcdefghijklmnopqrstuvwxyz0123456789")
expect(github, "[REDACTED]", "ghp_")
oauth = redact("token gho_abcdefghijklmnopqrstuvwxyz0123456789")
expect(oauth, "[REDACTED]", "gho_")

submission = redact("SUBMISSION_TOKEN=" + FIXTURE_TOKEN)
expect(submission, "SUBMISSION_TOKEN=[REDACTED]", FIXTURE_TOKEN)

kept = redact("missing config: config/settings.yml is absent")
if kept != "missing config: config/settings.yml is absent":
    raise SystemExit(kept)

marked = "before \x1b[8mha:////SECRET\x1b[0m[Pipeline] stage"
cleaned = clean_console(marked)
if "ha:////" in cleaned or "\x1b" in cleaned or "[Pipeline] stage" not in cleaned:
    raise SystemExit(repr(cleaned))

print("redaction checks passed")
