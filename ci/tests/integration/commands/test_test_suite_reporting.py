"""
---
kind: tests
component: command-integration
purpose: Retain separate native test suite counts across job execution and build recovery.
tests: [ci/ci_tools/execution/job.py, ci/ci_tools/storage/hosted.py, ci/ci_tools/reporting/test_results.py]
context:
  architecture: ci/docs/architecture/execution.md
  requirements: ci/docs/design/summary.yml
---
"""

import json


def recover(mock_ci, output):
    """Retain the produced output and recover it through the actual owner command."""
    mock_ci.retain_artifacts(output)
    repo, rev = mock_ci.repository, mock_ci.revision
    mock_ci.expect_gh("auth", "setup-git")
    mock_ci.expect_gh(
        "api", f"repos/{repo}/actions/runs/42/attempts/1", response=mock_ci.completed_run()
    )
    mock_ci.expect_gh("api", f"repos/{repo}/git/ref/heads/dev", response={"object": {"sha": rev}})
    result = mock_ci.submit("/ci build store 42 1")["result"]
    assert set(result["snapshots"]) == {"build/dev"}
    record = json.loads(mock_ci.git(mock_ci.remote, "show", "build/dev:record.json"))
    return record


def test_suite_counts_survive_job_and_recovery(mock_ci):
    """summary-06, sys05-21: Retain actual CI unit and integration results through recovery.

    Scenario:
    - Run the real job CLI with a mixed native pytest result from simulated Woodpecker.
    - Inspect the job summary, aggregate, suite breakdown and manifest.
    - Recover retained ZIP artifacts through the real remote store command and verify
      the same suite counts in the compact record on the actual local build ref.
    """
    mock_ci.woodpecker.pytest_report = (
        '<testsuite tests="3"><testcase file="tests/unit/test_one.py"/>'
        '<testcase file="tests/unit/test_two.py"/>'
        '<testcase file="tests/integration/test_one.py"/></testsuite>'
    )
    output = mock_ci.build()
    evidence = json.loads((output / "job.json").read_text())
    expected = {
        "ci-unit": {"passed": 2, "failed": 0, "errors": 0, "skipped": 0},
        "ci-integration": {"passed": 1, "failed": 0, "errors": 0, "skipped": 0},
    }
    assert evidence["test_suites"] == expected
    assert evidence["test_counts"] == {"passed": 3, "failed": 0, "errors": 0, "skipped": 0}
    assert json.loads((output / "manifest.json").read_text())["producer"] == evidence
    summary = (output / "reports/summary.md").read_text()
    assert "| CI unit | 2 | 0 | 0 | 0 |" in summary
    assert "| CI integration | 1 | 0 | 0 | 0 |" in summary
    record = recover(mock_ci, output)
    assert record["build_evidence"] == record["output_evidence"] == "verified"
    assert record["build"]["test_suites"] == expected
    assert record["build"]["tests"] == evidence["test_counts"]
    assert (
        mock_ci.git(mock_ci.remote, "show", "build/dev:output/ci-pytest/tests/ci-unit.xml")
        == (output / "tests/ci-unit.xml").read_text()
    )


def test_unreadable_native_report_survives_job_and_recovery(mock_ci):
    """summary-01, summary-06, sys05-04: Keep a native report whose encoding is unreadable.

    Scenario:
    - The simulated native workflow exits successfully but writes an XML report
      with an unsupported encoding. The real job must finish and retain its report.
    - The count breakdown is unavailable, rather than zero or an exception.
    - Recover the original report through the real store command. Its exact bytes
      and unavailable counts remain intact; aggregate native exit stays separate.
    """
    raw = '<?xml version="1.0" encoding="unknown-encoding"?><testsuite tests="1"/>'
    mock_ci.woodpecker.pytest_report = raw
    output = mock_ci.build()
    evidence = json.loads((output / "job.json").read_text())
    assert evidence["exit_code"] == 0 and evidence["passed"] is True
    assert evidence["test_counts"] is None
    assert evidence["test_suites"] == {"ci-pytest-unclassified": None}
    assert json.loads((output / "manifest.json").read_text())["producer"] == evidence
    summary = (output / "reports/summary.md").read_text()
    assert "| CI pytest (unclassified) | — | — | — | — |" in summary
    record = recover(mock_ci, output)
    assert record["build_evidence"] == record["output_evidence"] == "verified"
    assert record["build"]["tests"] is None
    assert record["build"]["test_suites"] == evidence["test_suites"]
    assert (
        mock_ci.git(mock_ci.remote, "show", "build/dev:output/ci-pytest/tests/ci-unit.xml") == raw
    )
