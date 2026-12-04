"""Workspace bundle checks. No Jenkins and no GitHub."""

import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from write_summary import build_summary, discover_junit_files, junit_counts, failing_tests, read_change

JUNIT = """<?xml version="1.0" encoding="UTF-8"?>
<testsuite name="rspec" tests="2" failures="1" errors="0" skipped="0">
  <testcase classname="spec.example" name="passes" time="0"/>
  <testcase classname="spec.example" name="fails" time="0">
    <failure message="expected 1 got 0"/>
  </testcase>
</testsuite>
"""


def main():
    with tempfile.TemporaryDirectory() as tmp:
        workspace = Path(tmp)
        (workspace / "tmp" / "test").mkdir(parents=True)
        (workspace / "tmp" / "test" / "rspec.xml").write_text(JUNIT, encoding="utf-8")
        (workspace / "stage-results.txt").write_text(
            "Checkout|SUCCESS|2\nBuild|FAILURE|9\n", encoding="utf-8"
        )
        (workspace / "git-metadata.txt").write_text(
            "repository=https://github.com/hmcts/hwf-publicapp.git\nrevision=abc123\nbranch=local\n",
            encoding="utf-8",
        )
        (workspace / "failure-mode.txt").write_text("compile_error\n", encoding="utf-8")
        (workspace / "pipeline-log.txt").write_text(
            "startup debug credential=AKIA-DECOY-DO-NOT-LEAK\n", encoding="utf-8"
        )
        pod = workspace / "pods-logs-functional"
        pod.mkdir()
        (pod / "help-with-fees-publicapp-local.log").write_text(
            "DATABASE_URL=postgres://hwf:hwf-secret-password@postgres:5432/hwf_test\n",
            encoding="utf-8",
        )
        env = os.environ.copy()
        env["PYTHONPATH"] = str(ROOT)
        completed = subprocess.run(
            [
                sys.executable,
                str(ROOT / "write_summary.py"),
                "--build-number", "7",
                "--result", "FAILURE",
                "--workspace", str(workspace),
                "--output", str(workspace / "build-summary.txt"),
            ],
            check=False,
            env=env,
            text=True,
            capture_output=True,
        )
        if completed.returncode != 0:
            raise SystemExit(completed.stderr or completed.stdout)
        text = (workspace / "build-summary.txt").read_text(encoding="utf-8")
        for needle in (
            "failure_mode: compile_error",
            "revision: abc123",
            "- Build: FAILURE (9s)",
            "pass: 1",
            "fail: 1",
            "spec.example.fails: expected 1 got 0",
            "pods-logs-functional/help-with-fees-publicapp-local.log",
            "[REDACTED]",
        ):
            if needle not in text:
                raise SystemExit("missing %r\n%s" % (needle, text))
        for forbidden in ("AKIA-DECOY-DO-NOT-LEAK", "hwf-secret-password"):
            if forbidden in text:
                raise SystemExit("leaked %r" % forbidden)
        counts = junit_counts(workspace / "tmp" / "test")
        if counts != (1, 1, 0):
            raise SystemExit(counts)
        if failing_tests(workspace / "tmp" / "test") != ["spec.example.fails: expected 1 got 0"]:
            raise SystemExit(failing_tests(workspace / "tmp" / "test"))

    off = os.environ.copy()
    off["PUBLISH_FAILURE_BUNDLE"] = "false"
    off["PYTHONPATH"] = str(ROOT)
    published = subprocess.run(
        [sys.executable, str(ROOT / "publish_bundle.py"), "--file", "unused", "--build-number", "1"],
        check=False,
        env=off,
        text=True,
        capture_output=True,
    )
    if published.returncode != 0 or "GitHub publish is off" not in published.stdout:
        raise SystemExit(published.stdout + published.stderr)

    summary = build_summary(1, "SUCCESS", "", [], [], "ok")
    if "failure_mode: not recorded" not in summary or "change_set: not recorded" not in summary:
        raise SystemExit(summary)

    with tempfile.TemporaryDirectory() as tmp:
        workspace = Path(tmp)
        report = workspace / "cucumber-reports"
        report.mkdir()
        (report / "result.xml").write_text(
            """<?xml version="1.0" encoding="UTF-8"?>
<testsuite name="cucumber" tests="1" failures="1" errors="0" skipped="0">
  <testcase classname="Change user details" name="User profile is saved">
    <failure message="failed User profile is saved"><![CDATA[Scenario: User profile is saved
Given I am admin on the staff page
Message:
Address already in use - bind(2) for "127.0.0.1" port 3000 (Errno::EADDRINUSE)
features/change_user_details.feature:15:in `I am admin on the staff page']]></failure>
  </testcase>
</testsuite>
""",
            encoding="utf-8",
        )
        (workspace / "settings.xml").write_text("<settings><password>visible</password></settings>", encoding="utf-8")
        nested = workspace / "node_modules" / "pkg"
        nested.mkdir(parents=True)
        (nested / "ignored.xml").write_text(JUNIT, encoding="utf-8")
        (workspace / "tmp" / "test").mkdir(parents=True)
        (workspace / "tmp" / "test" / "none.xml").write_text(
            "<testsuite name=\"none\" tests=\"0\"></testsuite>", encoding="utf-8"
        )
        found = discover_junit_files(workspace)
        if found != [report / "result.xml"]:
            raise SystemExit(found)
        failures = failing_tests(found)
        if not failures or "Address already in use" not in failures[0] or "features/" in failures[0]:
            raise SystemExit(failures)
        if junit_counts(found) != (0, 1, 0):
            raise SystemExit(junit_counts(found))

        git_env = os.environ.copy()
        git_env.update({
            "GIT_AUTHOR_NAME": "bundle-test",
            "GIT_AUTHOR_EMAIL": "bundle-test@example.com",
            "GIT_COMMITTER_NAME": "bundle-test",
            "GIT_COMMITTER_EMAIL": "bundle-test@example.com",
        })
        for command in (
            ["git", "init"],
            ["git", "checkout", "-b", "PR-2733"],
            ["git", "add", "settings.xml"],
            ["git", "commit", "-m", "fixture"],
            ["git", "remote", "add", "origin", "https://github.com/hmcts/hwf-staffapp.git"],
        ):
            completed = subprocess.run(command, cwd=workspace, env=git_env, check=False, text=True, capture_output=True)
            if completed.returncode != 0:
                raise SystemExit(completed.stderr or completed.stdout)
        change = read_change(workspace)
        head = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=workspace, check=True, text=True, capture_output=True
        ).stdout.strip()
        if change.get("revision") != head or change.get("branch") != "PR-2733":
            raise SystemExit(change)
        if change.get("repository") != "https://github.com/hmcts/hwf-staffapp.git":
            raise SystemExit(change)
        subprocess.run(
            ["git", "remote", "set-url", "origin", "https://x-access-token:not-a-real-secret@github.com/hmcts/hwf-staffapp.git"],
            cwd=workspace, check=True, capture_output=True,
        )
        if read_change(workspace).get("repository") != "https://github.com/hmcts/hwf-staffapp.git":
            raise SystemExit(read_change(workspace))

        (workspace / "tmp" / "test" / "rspec.xml").write_text(JUNIT, encoding="utf-8")
        preferred = discover_junit_files(workspace)
        if preferred != [workspace / "tmp" / "test" / "rspec.xml"]:
            raise SystemExit(preferred)

    print("write_summary checks passed")


if __name__ == "__main__":
    main()
