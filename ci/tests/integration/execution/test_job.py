"""
---
kind: tests
component: job
purpose: Run native jobs and retain their actual execution results.
tests:
  - ci/ci_tools/execution/job.py
  - ci/ci_tools/storage/run_record.py
context:
  architecture: ci/docs/architecture/job.md
  requirements: ci/docs/design/job.yml
---
"""

import json
from pathlib import Path
from unittest.mock import patch

import pytest

from ci.ci_tools.execution.job import JobExecution, execute_job
from ci.tests.support.local_git import git


def head(root):
    """Return the checked-out Git revision expected by the job."""
    return git(root, "rev-parse", "HEAD")


@pytest.mark.parametrize("exit_code", [0, 7])
def test_one_native_invocation(job_checkout, tmp_path, exit_code, monkeypatch):
    """job-02, sys01-05, sys05-02, sys05-05: Retain the actual exit code, revision and selected workflow."""
    github_summary = tmp_path / "github.md"
    github_summary.write_text("Existing summary\n")
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(github_summary))
    monkeypatch.setenv("GITHUB_EVENT_NAME", "workflow_dispatch")
    output = tmp_path / "run"
    with patch("ci.ci_tools.execution.job.run_process", return_value=exit_code) as run:
        assert (
            execute_job(job_checkout, output, expected_revision=head(job_checkout), pr=1)
            == exit_code
        )
    run.assert_called_once()
    argv = run.call_args.args[1]
    assert argv[-1] == str(job_checkout / ".woodpecker/selected.yml")
    assert "SELECTION=tests/test_one.py::test_a" in argv
    assert "JOB_OUTPUT=" + output.as_posix() in argv
    result = json.loads((output / "job.json").read_text())
    assert result["passed"] == (exit_code == 0)
    assert result["exit_code"] == exit_code and result["revision"] == head(job_checkout)
    assert result["workflows"] == ["selected"]
    assert result["pr"] == 1
    assert result["event"] == "workflow_dispatch"
    events = [json.loads(line) for line in (output / "logs/events.jsonl").read_text().splitlines()]
    assert [event["event"] for event in events] == ["job_started", "job_finished"]
    assert events[-1]["source_event"] == result["event"]
    assert events[-1]["exit_code"] == exit_code
    from ci.ci_tools.storage.artifacts import fingerprint

    manifest = json.loads((output / "manifest.json").read_text())
    assert manifest["schema_version"] == 2
    assert manifest["files"]["job.json"] == fingerprint(output / "job.json")
    assert manifest["producer"] == result
    assert manifest["files"]["reports/summary.md"] == fingerprint(output / "reports/summary.md")
    summary = (output / "reports/summary.md").read_text()
    assert f"| Result | {'passed' if exit_code == 0 else 'failed'} |" in summary
    assert github_summary.read_text() == "Existing summary\n"


def test_multiple_native_files(job_checkout, tmp_path, monkeypatch):
    """job-01: Pass only selected native definitions, unchanged, in one invocation."""
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    (job_checkout / ".ci/pr.yml").write_text("workflows: [selected, other]\nparameters: {}\n")
    (job_checkout / ".woodpecker/unselected.yml").write_text("not selected")

    def native(root, argv, log, *, label):
        files = sorted(Path(argv[-1]).glob("*.yml"))
        assert [p.name for p in files] == ["other.yml", "selected.yml"]
        assert all(p.read_bytes() == (root / ".woodpecker" / p.name).read_bytes() for p in files)
        return 0

    with patch("ci.ci_tools.execution.job.run_process", side_effect=native) as run:
        assert execute_job(job_checkout, tmp_path / "run") == 0
    run.assert_called_once()


def test_changed_checkout(job_checkout, tmp_path, mock_ci):
    """sys01-03: Do not run any native workflow when the checkout differs.

    Scenario:
    - Read the committed checkout SHA and create a new local commit.
    - Run the job against the earlier requested SHA.
    - The adapter reads the new HEAD, reports the mismatch and never starts Woodpecker.
    """
    requested = head(job_checkout)
    mock_ci.write("new-source.txt", "Changed source\n")
    mock_ci.git(job_checkout, "add", "new-source.txt")
    mock_ci.git(job_checkout, "commit", "-m", "Change after request")
    output = tmp_path / "run"
    assert execute_job(job_checkout, output, expected_revision=requested) == 1
    assert not mock_ci.native_calls
    result = json.loads((output / "job.json").read_text())
    assert result["revision"] == head(job_checkout) != requested
    assert result["error"] == "Checkout revision does not match request"
    assert result["passed"] is False


def test_job_retains_native_workflow_results(job_checkout, tmp_path, monkeypatch):
    """job-05: Keep separate observed outcomes and the actual request parameters."""
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    (job_checkout / ".ci/pr.yml").write_text(
        "workflows: [selected, other]\nparameters: {SELECTION: one}\n"
    )
    output = tmp_path / "run"

    def native(root, argv, log, *, label):
        reports = output / "reports/workflows"
        reports.mkdir(parents=True)
        (reports / "selected.txt").write_text("started\ntests/unit.xml\nexit=7\n")
        return 7

    with patch("ci.ci_tools.execution.job.run_process", side_effect=native):
        assert execute_job(job_checkout, output) == 7
    record = json.loads((output / "job.json").read_text())
    assert record["workflow_results"] == {"selected": {"exit_code": 7, "paths": ["tests/unit.xml"]}}
    assert record["parameters"] == {"SELECTION": "one"}


@pytest.mark.parametrize("exit_code", [0, 7])
def test_retained_trigger_is_part_of_build_evidence(job_checkout, tmp_path, monkeypatch, exit_code):
    """job-06, sys05-15, sys05-18: Preserve the trigger and reason on success and failure."""
    from ci.ci_tools.storage.run_record import compact_job

    trigger = {
        "target": "DEV",
        "trigger": "issue_comment",
        "requested_by": "owner",
        "application": "ChatGPT Codex Connector",
        "workflow_actor": "github-actions[bot]",
        "command": '/ci job dev --reason "Verify CR-078"',
        "reason": "Verify CR-078",
        "source": "https://github.com/owner/repo/issues/1#issuecomment-42",
        "run_id": "42",
        "attempt": "1",
        "retry_actor": None,
    }
    source = tmp_path / "trigger.json"
    source.write_text(json.dumps(trigger))
    monkeypatch.setenv("CI_BUILD_TRIGGER_FILE", str(source))
    monkeypatch.setenv("GITHUB_RUN_ID", "42")
    monkeypatch.setenv("GITHUB_RUN_ATTEMPT", "1")
    output = tmp_path / "run"
    with patch("ci.ci_tools.execution.job.run_process", return_value=exit_code):
        assert execute_job(job_checkout, output) == exit_code
    evidence = json.loads((output / "job.json").read_text())
    manifest = json.loads((output / "manifest.json").read_text())
    assert evidence["build_trigger"] == trigger
    assert manifest["producer"]["build_trigger"] == trigger
    assert compact_job(evidence)["build_trigger"] == trigger
    summary = (output / "reports/summary.md").read_text()
    assert summary.startswith("## Build trigger\n")
    assert "| Reason | Verify CR-078 |" in summary


@pytest.mark.parametrize(
    "marker",
    ["invalid start\n", "started\nexit=7\n", "started\n"],
)
def test_successful_process_with_invalid_workflow_evidence(job_checkout, tmp_path, marker):
    """job-02, sys05-01, sys05-04: Do not report a passed job with invalid evidence."""
    from ci.ci_tools.storage.run_record import compact_job

    output = tmp_path / "run"

    def native(root, argv, log, *, label):
        reports = output / "reports/workflows"
        reports.mkdir(parents=True)
        (reports / "selected.txt").write_text(marker)
        return 0

    with patch("ci.ci_tools.execution.job.run_process", side_effect=native):
        assert execute_job(job_checkout, output) == 1
    result = json.loads((output / "job.json").read_text())
    assert result["exit_code"] == 0
    assert result["passed"] is False
    assert result["workflow_evidence_error"] == result["error"]
    assert json.loads((output / "manifest.json").read_text())["producer"] == result
    summary = (output / "reports/summary.md").read_text()
    assert "| Result | failed |" in summary
    assert "| Exit code | 0 |" in summary
    assert result["error"] in summary
    with pytest.raises(ValueError):
        compact_job(result)


def test_independent_job_objects(job_checkout, tmp_path):
    """job-02, job-03: Two jobs keep separate requests and results."""
    (job_checkout / ".ci/dev.yml").write_text("workflows: [other]\nparameters: {}\n")
    first = JobExecution(job_checkout, tmp_path / "pr", expected_revision=head(job_checkout), pr=42)
    second = JobExecution(job_checkout, tmp_path / "dev", request_file=".ci/dev.yml")
    assert not first.output.exists()
    assert not second.output.exists()
    with patch("ci.ci_tools.execution.job.run_process", side_effect=[0, 7]):
        assert first.run() == 0
        assert second.run() == 7
    assert first.result["workflows"] == ["selected"]
    assert second.result["workflows"] == ["other"]
    assert first.result["pr"] == 42
    assert second.result["pr"] is None
    assert first.result["exit_code"] == 0
    assert second.result["exit_code"] == 7
    assert json.loads((first.output / "job.json").read_text()) == first.result
    assert json.loads((second.output / "job.json").read_text()) == second.result
