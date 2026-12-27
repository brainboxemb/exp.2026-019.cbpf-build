"""
---
kind: tests
component: summary
purpose: "Render actual evidence fixtures without invoking GitHub or build tools."
context:
  architecture: ci/docs/architecture/execution.md
  requirements: ci/docs/design/summary.yml
---
"""

# Render job and command reports from small saved JSON and JUnit fixtures.
# Check the displayed result, test counts, request identity and missing or invalid
# evidence. A child process also checks reporting without installed packages.

import json
import subprocess
import sys
from pathlib import Path

import pytest

from ci.ci_tools.reporting.summary import RunReport, junit_counts, report


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


def test_junit_leaf_counts_and_errors(tmp_path):
    """summary-01: Count leaf JUnit results and mark absent or malformed reports unavailable.

    Scenario:
    - Write nested JUnit suites with five tests, one failure, one error and one skip on the leaf
      suite.
    - Read counts and expect two passed, one failed, one error and one skipped, without
      double-counting parents.
    - Supply an empty report list or malformed XML and expect None.
    """
    xml = tmp_path / "test.xml"
    xml.write_text(
        '<testsuites tests="5"><testsuite tests="5">'
        '<testsuite tests="5" failures="1" errors="1" skipped="1"/>'
        "</testsuite></testsuites>"
    )
    assert junit_counts([xml]) == (2, 1, 1, 1)
    assert junit_counts([]) is None
    xml.write_text("<broken")
    assert junit_counts([xml]) is None


def test_job_summary_preserves_status_and_counts(tmp_path):
    """summary-01, sys05-01, sys05-02, sys05-03: Report the actual failure, native test counts and escaped diagnostic text.

    Scenario:
    - Write job.json for revision abc, failed with exit code 7, three passed and one failed test,
      and diagnostic Native | failure.
    - Render a failed job report.
    - Expect revision abc, result failed, native counts 3/1/0/0 and an escaped pipe in the
      diagnostic.
    """
    output = tmp_path / "output"
    write_json(
        output / "job.json",
        {
            "revision": "abc",
            "workflows": ["tests"],
            "passed": False,
            "exit_code": 7,
            "duration_s": 1.2,
            "test_counts": {"passed": 3, "failed": 1, "errors": 0, "skipped": 0},
            "error": "Native | failure",
        },
    )
    result = report(output, "job", job_status="failure")
    assert "| Revision | abc |" in result
    assert "| Result | failed |" in result
    assert "| 3 | 1 | 0 | 0 |" in result
    assert "Native &#124; failure" in result


def test_missing_job_evidence(tmp_path):
    """sys05-04, summary-01: Report missing job evidence as unavailable.

    Scenario:
    - Supply a nonexistent output directory and native failure status.
    - Render a job report.
    - Expect text stating evidence unavailable.
    """
    assert "evidence unavailable" in report(tmp_path / "out", "job", job_status="failure")


@pytest.mark.parametrize(
    "action,result,expected",
    [
        ("job", {"state": "requested", "branch": "dev"}, "not yet verified"),
        (
            "merge",
            {"method": "squash", "verification": {"state": "requested"}},
            "requested separately",
        ),
        (
            "cleanup",
            {"branches": [{"name": "feature/a", "status": "deleted", "reason": "merged"}]},
            "deleted",
        ),
        ("release", {"status": "prepared", "tag": "v0.1.0", "wheels": {}}, "v0.1.0"),
        ("timing", {"jobs": [{"name": "Build", "duration_s": 3.0}]}, "3.000 s"),
    ],
)
def test_command_reports(tmp_path, action, result, expected):
    """summary-02: Render the actual command and operation result in the command report.

    Scenario:
    - Write successful command.json for job request, merge with verification requested, branch
      cleanup, release v0.1.0 or a 3-second timing result.
    - Render each command report.
    - Expect its operation-specific text and /ci <action> in the command table above the Event row.
    """
    write_json(
        tmp_path / "command/command.json",
        {"status": "success", "request": {"action": action, "args": []}, "result": result},
    )
    result = report(tmp_path, "command")
    assert expected in result
    assert f"| Command | /ci {action} |" in result.split("| Event |")[0]


def test_failed_command_is_not_success(tmp_path):
    """summary-02: Report rejected command evidence as failure and escape external diagnostic text.

    Scenario:
    - Write command.json with status failed, no command and error <invalid>|request.
    - Render the report.
    - Expect Command failed, command unavailable and escaped angle brackets and pipe in the error.
    """
    write_json(
        tmp_path / "command/command.json", {"status": "failed", "error": "<invalid>|request"}
    )
    result = report(tmp_path, "command")
    assert "Command failed" in result
    assert "| Command | unavailable |" in result
    assert "&lt;invalid&gt;&#124;request" in result


def test_full_command_is_visible_at_top(tmp_path):
    """summary-02: Retain the full validated command, including arguments.

    Scenario:
    - Save successful merge command evidence for PR 84, SHA a repeated 40 times, apply and squash
      into DEV.
    - Render the report with a GitHub summary destination.
    - Expect the complete command above the Event row and identical contents in github.md and
      reports/summary.md.
    """
    sha = "a" * 40
    write_json(
        tmp_path / "command.json",
        {
            "status": "success",
            "request": {"action": "merge", "args": ["84", sha, "apply"]},
            "result": {"number": 84, "target": "dev", "method": "squash"},
        },
    )
    summary = tmp_path / "github.md"
    result = report(tmp_path, "command", github_summary=summary)
    assert f"| Command | /ci merge 84 {sha} apply |" in result.split("| Event |")[0]
    assert summary.read_text() == result
    assert (tmp_path / "reports/summary.md").read_text() == result


def test_command_listener_without_site_packages(tmp_path):
    """Import the listener and render a saved command report without site packages.

    Scenario:
    - Save a command.json describing /ci job dev.
    - Start Python with -S to import the listener main function, then run python -S -m ci report
      for that directory.
    - Expect successful subprocesses and the complete /ci job dev command in stdout. This imports
      the listener; it does not dispatch a job.
    """
    root = Path(__file__).resolve().parents[3]
    write_json(
        tmp_path / "command.json",
        {"status": "success", "request": {"action": "job", "args": ["dev"]}},
    )
    subprocess.run(
        [sys.executable, "-S", "-c", "from ci.ci_tools.commands.dispatcher import main"],
        cwd=root,
        check=True,
    )
    result = subprocess.run(
        [
            sys.executable,
            "-S",
            "-m",
            "ci",
            "report",
            "--kind",
            "command",
            "--output",
            str(tmp_path),
        ],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
    )
    assert "| Command | /ci job dev |" in result.stdout


def test_run_report_identifies_native_attempt(tmp_path, monkeypatch):
    """sys05-06: Report the actual GitHub Actions run ID and attempt number.

    Scenario:
    - Set GITHUB_RUN_ID=42 and GITHUB_RUN_ATTEMPT=3.
    - Render a job report with native failure status.
    - Expect Run / attempt = 42 / 3.
    """
    monkeypatch.setenv("GITHUB_RUN_ID", "42")
    monkeypatch.setenv("GITHUB_RUN_ATTEMPT", "3")
    result = report(tmp_path, "job", job_status="failure")
    assert "| Run / attempt | 42 / 3 |" in result


@pytest.mark.parametrize(
    "fields",
    [
        {},
        {"passed": "false", "exit_code": 0},
        {"passed": True, "exit_code": 1},
        {"passed": True, "exit_code": False},
        {"passed": True},
    ],
)
def test_unavailable_job_result_is_not_success_or_failure(tmp_path, fields):
    """summary-01, sys05-04: Do not invent a result from absent or contradictory status.

    Scenario:
    - Write job.json with missing status, a string instead of a boolean, a contradictory exit code,
      a boolean exit code or no exit code.
    - Render the job report.
    - Expect Result=unavailable, not an invented successful or failed result.
    """
    write_json(tmp_path / "job.json", fields)
    result = report(tmp_path, "job")
    assert "| Result | unavailable |" in result


@pytest.mark.parametrize(
    "counts",
    [
        [],
        {"passed": 3},
        {"passed": 3, "failed": -1, "errors": 0, "skipped": 0},
        {"passed": "3", "failed": 0, "errors": 0, "skipped": 0},
        {"passed": True, "failed": 0, "errors": 0, "skipped": 0},
    ],
)
def test_invalid_counts_are_unavailable(tmp_path, counts):
    """summary-01, sys05-04: Preserve a known outcome but never render invalid counts.

    Scenario:
    - Write a successful job with invalid test_counts: list, missing fields, negative count, string
      count or boolean count.
    - Render the job report.
    - Expect Result=passed to remain, but the four test count cells to be unavailable.
    """
    write_json(
        tmp_path / "job.json",
        {"passed": True, "exit_code": 0, "test_counts": counts},
    )
    result = report(tmp_path, "job")
    assert "| Result | passed |" in result
    assert "| — | — | — | — |" in result


@pytest.mark.parametrize(
    "evidence",
    [
        {"status": "pending"},
        {"status": "success", "result": []},
        {"status": "success", "request": []},
    ],
)
def test_invalid_command_status_or_shape_is_unavailable(tmp_path, evidence):
    """summary-02, sys05-04: Invalid command evidence must not imply completion.

    Scenario:
    - Write command.json with status pending or success with a list where result or request must be
      a mapping.
    - Render the command report.
    - Expect Incomplete evidence and Invalid command evidence, with neither Command completed nor
      Command failed.
    """
    write_json(tmp_path / "command.json", evidence)
    result = report(tmp_path, "command")
    assert "Incomplete evidence" in result
    assert "Invalid command evidence" in result
    assert "Command completed" not in result
    assert "Command failed" not in result


def test_run_reports_read_independent_output_directories(tmp_path):
    """summary-01, summary-02: Keep separate output files and actual result states.

    Scenario:
    - Create a failed job for revision first and a separate successful command requesting a DEV
      job.
    - Call RunReport.write for both directories.
    - Expect the job text to report only its failed revision, the command text to show /ci job dev
      and not yet verified, no generated summary in first and the matching saved summary in second.
    """
    first = tmp_path / "first"
    second = tmp_path / "second"
    write_json(first / "job.json", {"revision": "first", "passed": False, "exit_code": 7})
    write_json(
        second / "command.json",
        {
            "status": "success",
            "request": {"action": "job", "args": ["dev"]},
            "result": {"state": "requested", "branch": "dev"},
        },
    )
    job = RunReport(first, "job", job_status="failure")
    command = RunReport(second, "command")
    job_text = job.write()
    command_text = command.write()
    assert "| Revision | first |" in job_text
    assert "| Result | failed |" in job_text
    assert "Command completed" not in job_text
    assert "| Command | /ci job dev |" in command_text
    assert "not yet verified" in command_text
    assert "| Revision | first |" not in command_text
    assert not (first / "reports/summary.md").exists()
    assert (second / "reports/summary.md").read_text() == command_text
