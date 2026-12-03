"""Turn a published failure bundle into the four tool responses."""

import re

INDEX_ROW = re.compile(r"^\|\s*(\d+)\s*\|\s*(\S+)\s*\|\s*`([^`]*)`\s*\|")


def section(text, heading):
    lines = text.splitlines()
    start = None
    for index, line in enumerate(lines):
        if line.strip() == heading:
            start = index + 1
            break
    if start is None:
        return []
    body = []
    for line in lines[start:]:
        if line.startswith("# "):
            break
        body.append(line)
    return body


def header_fields(text):
    fields = {}
    for line in text.splitlines():
        if line.startswith("# ") and line.strip() != "# Jenkins build":
            break
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        if key in ("build", "result", "failure_mode"):
            fields[key] = value.strip()
    return fields


def runtime_flags(text):
    flags = []
    for line in section(text, "# Runtime flags"):
        if line.strip() == "runtime_flags: none":
            return []
        if line.startswith("- "):
            flags.append(line[2:].strip())
    return flags


def failing_tests(text):
    items = []
    for line in section(text, "# Failing tests"):
        if line.startswith("- "):
            items.append(line[2:].strip())
    if items == ["none"]:
        return []
    return items


def console_lines(text):
    body = section(text, "# Console tail")
    for index, line in enumerate(body):
        if line == "---":
            return body[index + 1:]
    return []


def index_rows(readme):
    rows = []
    for line in readme.splitlines():
        match = INDEX_ROW.match(line)
        if match:
            rows.append((int(match.group(1)), match.group(2), match.group(3)))
    return rows


def format_list(rows):
    if not rows:
        return "No builds published in the GitHub bundles directory."
    lines = []
    for number, result, mode in rows:
        lines.append("number=%s result=%s timestamp=unknown failure_mode=%s" % (number, result, mode))
    return "\n".join(lines)


def format_build(text, source):
    fields = header_fields(text)
    number = fields.get("build", "unknown")
    result = fields.get("result", "unknown")
    mode = fields.get("failure_mode", "unknown")
    lines = [
        "number: %s" % number,
        "result: %s" % result,
        "building: false",
        "duration_ms: not recorded",
        "timestamp: not recorded",
        "source: %s" % source,
        "parameters:",
        "- FAILURE_MODE=%s" % mode,
        "- HWF_REF=not recorded in the GitHub bundle",
        "culprits: not recorded",
        "change_set:",
        "- not recorded in the GitHub bundle",
        "runtime_flags:",
    ]
    flags = runtime_flags(text)
    if flags:
        for flag in flags:
            lines.append("- " + flag)
    else:
        lines.append("- none")
    return "\n".join(lines)


def format_tests(text, number):
    fields = header_fields(text)
    result = fields.get("result", "unknown")
    items = failing_tests(text)
    lines = [
        "build: %s" % number,
        "pass: unknown",
        "fail: %s" % len(items),
        "skip: unknown",
        "failed_cases:",
    ]
    if not items:
        if result == "FAILURE":
            return (
                "build: %s\nfailed_cases: none\nnote: no test report. "
                "The Unit test and Feature test stages may not have run."
            ) % number
        lines.append("- none")
        return "\n".join(lines)
    for item in items:
        lines.append("- %s [FAILED]: %s" % _split_case(item))
    return "\n".join(lines)


def _split_case(item):
    label, separator, message = item.partition(": ")
    if not separator:
        return item, item
    return label, message


def format_console(text, number, count):
    kept = console_lines(text)[-count:]
    header = "build: %s\nlines: %s\n---" % (number, len(kept))
    return header + "\n" + "\n".join(kept)
