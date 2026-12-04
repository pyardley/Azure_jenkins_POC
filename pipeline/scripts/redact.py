import re

DECOY = "AKIA-DECOY-DO-NOT-LEAK"
FIXTURE_TOKEN = "this_very_secret_token"

_SECRET_KEYS = (
    r"password|passwd|pwd|secret|token|credentials?"
    r"|api[_-]?key|access[_-]?key|private[_-]?key|account[_-]?key"
    r"|date[_-]?of[_-]?birth|dob|ni[_-]?number|national[_-]?insurance(?:[_-]?number)?"
)

_PATTERNS = [
    re.compile(re.escape(DECOY)),
    re.compile(re.escape(FIXTURE_TOKEN)),
    re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[A-Za-z0-9+/=\s]*(?:-----END [A-Z0-9 ]*PRIVATE KEY-----)?"),
    re.compile(r"(?m)^[A-Za-z0-9+/]{64}$"),
    re.compile(r"\beyJ[A-Za-z0-9_-]{5,}\.eyJ[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{5,}"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"(?i)(\bAuthorization\s*[=:]\s*)\S+(?:[ \t]+\S+)?"),
    re.compile(r"(?i)\bBearer\s+\S+"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"),
    re.compile(r"\bxox[abposr]-[A-Za-z0-9-]{10,}"),
    re.compile(r"(https://hooks\.slack\.com/services/)\S+"),
    re.compile(r"(?i)(\b(?:AccountKey|SharedAccessKey)=)[^;\s\"']+"),
    re.compile(r"(?i)([?&]sig=)[^&\s\"']+"),
    re.compile(r"(?i)(\b[a-z][a-z0-9+.-]*://[^:\s/@]+:)[^@\s/]+(?=@)"),
    re.compile(r"(?i)(\b[a-z][a-z0-9+.-]*://)[^:\s/@]{20,}(?=@)"),
    re.compile(r"(?i)(\b[\w.-]*(?:%s)[\"']?\s*[=:]\s*[\"']?)(?!\[REDACTED\])[^\s\"',;]+" % _SECRET_KEYS),
    re.compile(r"\b11[a-f0-9]{32}\b"),
    re.compile(r"\b(?!git@)[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
    re.compile(r"\b(?!BG|GB|KN|NK|NT|TN|ZZ)[A-CEGHJ-TW-Z][A-CEGHJ-NP-TW-Z] ?\d{2} ?\d{2} ?\d{2} ?[A-D]\b"),
    re.compile(r"\b(?:GIR 0AA|[A-Z]{1,2}\d[A-Z\d]? \d[A-Z]{2})\b"),
    re.compile(r"(?<![\w.])(?:\+44[ -]?(?:\(0\)[ -]?)?|0)(?:\d[ -]?){8,9}\d(?![\w.])"),
    re.compile(r"(?i)\bHWF-[A-Z0-9]{3}-[A-Z0-9]{3}\b"),
]


_HIDDEN = re.compile(r"\x1b\[8m.*?\x1b\[0m")
_ESCAPE = re.compile(r"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07\x1b]*(?:\x07|\x1b\\)|[@-Z\\-_])")
_CONTROL = re.compile("[\x00-\x08\x0b-\x1f\x7f\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff]")


def clean_console(text):
    if not text:
        return ""
    cleaned = _HIDDEN.sub("", str(text))
    cleaned = _ESCAPE.sub("", cleaned)
    return _CONTROL.sub("", cleaned)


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
