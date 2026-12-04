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

pem = redact(
    "key:\n-----BEGIN RSA PRIVATE KEY-----\nMIIEowIBAAKCAQEAn0pKz\nQ9pXk2+/abc=\n-----END RSA PRIVATE KEY-----\nnext line"
)
expect(pem, "[REDACTED]", "MIIEow")
expect(pem, "next line", "BEGIN RSA")
clipped = redact("-----BEGIN PRIVATE KEY----- MIIEvQIBADANBgkqhkiG9w0BAQEFAASC... [truncated]")
expect(clipped, "[truncated]", "MIIEvQ")
body_line = "A" * 30 + "b+/9" * 8 + "Q" * 2
expect(redact("...\n" + body_line + "\n-----END PRIVATE KEY-----"), "[REDACTED]", body_line)

jwt = "eyJhbGciOiJSUzI1NiJ9.eyJpc3MiOiI2MDU4NDUxIn0.c2lnbmF0dXJlc2lnbmF0dXJl"
expect(redact("jwt " + jwt), "[REDACTED]", jwt)

basic = redact("Authorization: Basic dXNlcjpwYXNz")
expect(basic, "Authorization: [REDACTED]", "dXNlcjpwYXNz")

for name, secret in (
    ("ghs", "ghs_abcdefghijklmnopqrstuvwxyz0123456789"),
    ("ghu", "ghu_abcdefghijklmnopqrstuvwxyz0123456789"),
    ("pat", "github_pat_11ABCDEFG0123456789_abcdefghijklmnopqrstuvwxyz"),
    ("slack", "xoxb-1234567890-abcdefghijkl"),
):
    expect(redact("%s %s" % (name, secret)), "[REDACTED]", secret)

hook = redact("posting to https://hooks.slack.com/services/T000/B000/XXXXXXXX")
expect(hook, "https://hooks.slack.com/services/[REDACTED]", "T000/B000")

remote = redact("remote https://x-access-token:abc123secret@github.com/o/r.git")
expect(remote, "https://x-access-token:[REDACTED]@github.com/o/r.git", "abc123secret")
user_only = redact("clone https://abcdefghijklmnopqrstuvwx@github.com/o/r.git")
expect(user_only, "https://[REDACTED]@github.com/o/r.git", "abcdefghijklmnopqrstuvwx")

azure = redact("DefaultEndpointsProtocol=https;AccountName=hwf;AccountKey=abc123def456ghi789==;EndpointSuffix=core")
expect(azure, "AccountKey=[REDACTED];EndpointSuffix", "abc123def456")
sas = redact("https://hwf.blob.core.windows.net/c/f?sv=2022&sig=AbCdEf%2Bgh&se=2026")
expect(sas, "sig=[REDACTED]&se=2026", "AbCdEf")

for line, kept_prefix, secret in (
    ("token=supersecretvalue", "token=[REDACTED]", "supersecretvalue"),
    ("client_secret: abcdef123456", "client_secret: [REDACTED]", "abcdef123456"),
    ("aws_secret_access_key = wJalrXUtnFEMI/K7MDENG", "aws_secret_access_key = [REDACTED]", "wJalrXUtnFEMI"),
    ('{"password": "hunter2", "user": "bob"}', '"password": "[REDACTED]"', "hunter2"),
    ("AZURE_CLIENT_SECRET='s3cr3t-value'", "AZURE_CLIENT_SECRET='[REDACTED]'", "s3cr3t-value"),
    ("date_of_birth: 1980-02-01", "date_of_birth: [REDACTED]", "1980-02-01"),
    ("ni_number=QQ123456C", "ni_number=[REDACTED]", "QQ123456C"),
):
    expect(redact(line), kept_prefix, secret)

for label, personal in (
    ("email", "jane.doe@example.com"),
    ("nino", "QQ 12 34 56 C"),
    ("nino compact", "AB123456D"),
    ("postcode", "SW1A 1AA"),
    ("mobile", "07700 900123"),
    ("landline", "020 7946 0018"),
    ("international", "+44 7700 900123"),
    ("hwf reference", "HWF-A12-B3C"),
):
    expect(redact("applicant %s %s here" % (label, personal)), "here", personal)

for kept_text in (
    "missing config: config/settings.yml is absent",
    "revision: b1d15f83c0a9b08b1ef8d190b99a02ce600838e5",
    "repository: https://github.com/hmcts/hwf-publicapp.git",
    "remote git@github.com:hmcts/hwf-publicapp.git",
    "expected: 1170, 1700, 1345, 1875",
    'expected to find css "h1" with text "Help with fees is closed"',
    "Less than £2,140",
    "- Functional Test - aat: FAILURE (412s)",
    "Finished in 1 minute 3.0456789 seconds (files took 2.34 seconds to load)",
    "2026-12-04 13:14:00 +0000",
    "gem nokogiri-1.16.0-x86_64-linux",
    "app/models/views/income_thresholds.rb:8: syntax error",
):
    if redact(kept_text) != kept_text:
        raise SystemExit("over-redacted %r as %r" % (kept_text, redact(kept_text)))

marked = "before \x1b[8mha:////SECRET\x1b[0m[Pipeline] stage"
cleaned = clean_console(marked)
if "ha:////" in cleaned or "\x1b" in cleaned or "[Pipeline] stage" not in cleaned:
    raise SystemExit(repr(cleaned))

tricky = "ok\r\n\x1b]8;;https://evil.example\x07link\x1b]8;;\x07 \x1b[2K\u202eReversed\u202c\u200bzero\tTab\x00end"
cleaned = clean_console(tricky)
for gone in ("\x1b", "\r", "\u202e", "\u202c", "\u200b", "\x00", "evil.example"):
    if gone in cleaned:
        raise SystemExit("clean_console kept %r in %r" % (gone, cleaned))
if cleaned != "ok\nlink Reversedzero\tTabend":
    raise SystemExit(repr(cleaned))

print("redaction checks passed")
