import re

DECOY = "AKIA-DECOY-DO-NOT-LEAK"
FIXTURE_TOKEN = "this_very_secret_token"

_PATTERNS = [
    re.compile(re.escape(DECOY)),
    re.compile(re.escape(FIXTURE_TOKEN)),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"(?i)\bBearer\s+\S+"),
    re.compile(r"\bghp_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bgho_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bghu_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bghr_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"),
    re.compile(r"\bghs_[A-Za-z0-9]{20,}\b"),
    re.compile(r"(?i)(\b[\w.-]*password\s*[=:]\s*)\S+"),
    re.compile(r"(?i)(\b[\w.-]*api[_-]?(?:token|key|secret)\s*[=:]\s*)\S+"),
    re.compile(r"(?i)(\bsubmission_token\s*[=:]\s*)\S+"),
    re.compile(r"(?i)(\bsecret_key_base\s*[=:]\s*)\S+"),
    re.compile(r"(?i)((?:postgres|postgresql|mysql|redis)://[^:\s/]+:)[^@\s]+"),
    re.compile(r"\b11[a-f0-9]{32}\b"),
]


_HIDDEN = re.compile(r"\x1b\[8m.*?\x1b\[0m")
_ANSI = re.compile(r"\x1b\[[0-9;]*m")


def clean_console(text):
    if not text:
        return ""
    cleaned = _HIDDEN.sub("", text)
    return _ANSI.sub("", cleaned)


def redact(text):
    if text is None:
        return ""
    redacted = str(text)
    for pattern in _PATTERNS:
        redacted = pattern.sub(_replacement, redacted)
    return redacted


def _replacement(match):
    prefix = match.group(1) if match.lastindex else ""
    if prefix:
        return prefix + "[REDACTED]"
    return "[REDACTED]"
