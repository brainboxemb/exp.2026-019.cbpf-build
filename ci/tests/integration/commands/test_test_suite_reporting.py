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
from pathlib import Path


def test_suite_counts_survive_job_and_recovery(mock_ci, monkeypatch):
    """summary-06, sys05-21: Retain actual CI unit and integration results through recovery.

    Scenario:
    - Run the real job CLI with a mixed native pytest result from simulated Woodpecker.
    - Inspect the job summary, aggregate, suite breakdown and manifest.
    - Recover retained ZIP artifacts through the real remote store command and verify
      the same suite counts in the compact record on the actual local build ref.
    """
    from ci.ci_tools.execution import job

    def native(root, argv, log, *, label):
        output = Path(
            next(arg.removeprefix("JOB_OUTPUT=") for arg in argv if arg.startswith("JOB_OUTPUT="))
        )
        report = output / "tests/ci-unit.xml"
        report.parent.mkdir()
        report.write_text(
            '<testsuite tests="3"><testcase file="tests/unit/test_one.py"/>'
            '<testcase file="tests/unit/test_two.py"/>'
            '<testcase file="tests/integration/test_one.py"/></testsuite>'
        )
        markers = output / "reports/workflows"
        markers.mkdir(parents=True)
        (markers / "ci-pytest.txt").write_text("started\ntests/ci-unit.xml\nexit=0\n")
        log.write_text("Simulated mixed native test output\n")
        return 0

    monkeypatch.setattr(job, "run_process", native)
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
    assert record["build_evidence"] == record["output_evidence"] == "verified"
    assert record["build"]["test_suites"] == expected
    assert record["build"]["tests"] == evidence["test_counts"]
    assert (
        mock_ci.git(mock_ci.remote, "show", "build/dev:output/ci-pytest/tests/ci-unit.xml")
        == (output / "tests/ci-unit.xml").read_text()
    )
