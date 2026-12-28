"""
---
kind: tests
component: run-record
purpose: Resolve the execution outcome from native run and job data.
tests:
  - ci/ci_tools/storage/run_record.py
  - ci/ci_tools/storage/run_history.py
  - ci/ci_tools/storage/evidence.py
context:
  architecture: ci/docs/architecture/publication.md
---
"""

import pytest

from ci.ci_tools.storage import run_history, run_record
from ci.ci_tools.storage.run_record import native_record
from ci.tests.support.run_records import REPO, no_download, producer, write_request


def test_missing_report_does_not_invent_test_results(monkeypatch):
    """sys05-04: Retain the native failure and mark missing build evidence unavailable."""
    monkeypatch.setattr(run_history, "read_run", lambda *args, **kwargs: producer())
    monkeypatch.setattr(run_history, "download_group", lambda *args, **kwargs: None)
    value = run_history.prepare_run(REPO, 42, 1)
    assert value["conclusion"] == "failure"
    assert value["build"] is None
    assert value["build_evidence"] == "unavailable"


def test_use_validated_build_without_another_download(monkeypatch):
    """Reuse already validated build evidence only for the matching native attempt."""
    monkeypatch.setattr(
        run_history, "read_run", lambda *args, **kwargs: producer(conclusion="success")
    )

    def unexpected(*args, **kwargs):
        pytest.fail("No duplicate download")

    monkeypatch.setattr(run_history, "download_group", unexpected)
    build = {"tasks": [], "timing_s": {"total": 0.1}, "tests": None}
    public = {
        "repository": REPO,
        "run_id": 42,
        "attempt": 1,
        "run_number": 12,
        "revision": "a" * 40,
        "build": build,
    }
    assert run_history.prepare_run(REPO, 42, 1, prepared_publication=public)["build"] == {
        "revision": "a" * 40,
        **build,
    }
    public["attempt"] = 2
    with pytest.raises(ValueError, match="identify"):
        run_history.prepare_run(REPO, 42, 1, prepared_publication=public)


@pytest.mark.parametrize("conclusion", ["success", "failure", "cancelled"])
def test_trusted_controller_records_completed_build_not_workflow(monkeypatch, conclusion):
    """hosted-publication-05: Read native build conclusion while storage is still running."""
    controller = producer(
        event="workflow_dispatch",
        head_branch="commands",
        head_sha="b" * 40,
        status="in_progress",
        conclusion=None,
        display_title="CI source " + "a" * 40 + " feature/topic 7",
    )
    job = {
        "name": "Build and test",
        "id": 99,
        "run_id": 42,
        "run_attempt": 1,
        "status": "completed",
        "conclusion": conclusion,
        "completed_at": controller["updated_at"],
    }
    monkeypatch.setattr(
        run_history,
        "gh_json",
        lambda *args: {"jobs": [job], "total_count": 1} if "/jobs?" in args[-1] else controller,
    )
    native = run_history.read_run(REPO, 42, 1, build_job=True)
    record = native_record(native, REPO)
    assert record["head_sha"] == "a" * 40
    assert record["head_branch"] == "feature/topic"
    assert record["requested_pr"] == 7
    assert record["controller_sha"] == "b" * 40
    assert record["build_job_id"] == 99
    assert record["conclusion"] == conclusion


@pytest.mark.parametrize(
    "jobs",
    [
        [],
        [
            {
                "name": "Build and test",
                "status": "in_progress",
                "run_id": 42,
                "run_attempt": 1,
                "id": 99,
            }
        ],
    ],
)
def test_incomplete_build_cannot_publish(monkeypatch, jobs):
    """hosted-publication-05: A missing or unfinished build job is not completed evidence."""
    controller = producer(head_branch="main", status="in_progress", conclusion=None)
    monkeypatch.setattr(
        run_history,
        "gh_json",
        lambda *args: (
            {"jobs": jobs, "total_count": len(jobs)} if "/jobs?" in args[-1] else controller
        ),
    )
    with pytest.raises(ValueError):
        run_history.read_run(REPO, 42, 1, build_job=True)


@pytest.mark.parametrize("outcome", ["success", "failure", "skipped"])
@pytest.mark.parametrize("live", [True, False])
@pytest.mark.parametrize("structured", [False, True])
def test_combined_job_preserves_execution_outcome(monkeypatch, tmp_path, outcome, live, structured):
    """hosted-publication-05: Storage cannot replace the actual build phase result."""
    controller = producer(
        event="workflow_dispatch",
        head_branch="commands",
        head_sha="b" * 40,
        status="in_progress" if live else "completed",
        conclusion=None if live else "failure",
        display_title="CI source " + "a" * 40 + " feature/topic 7",
    )
    job = {
        "name": "Build and test",
        "id": 99,
        "run_id": 42,
        "run_attempt": 1,
        "status": "in_progress" if live else "completed",
        "conclusion": None if live else "failure",
        "completed_at": None if live else controller["updated_at"],
        "steps": [
            {
                "name": "Execute selected job",
                "status": "completed",
                "conclusion": outcome,
                "completed_at": controller["updated_at"],
            },
            {"name": "Store build and context"},
        ],
    }
    monkeypatch.setattr(
        run_history,
        "gh_json",
        lambda *args: {"jobs": [job], "total_count": 1} if "/jobs?" in args[-1] else controller,
    )
    options = {"build_job": True, "build_outcome": outcome} if live else {}
    if structured:
        controller["display_title"] = "CI — PR #7"
        write_request(tmp_path)
        options["source"] = tmp_path
        monkeypatch.setattr(run_record, "download_group", no_download)
    resolved = run_history.read_run(REPO, 42, 1, **options)
    assert resolved["execution_outcome"] == outcome
    record = native_record(resolved, REPO)
    assert record["head_sha"] == "a" * 40
    assert record["build_job_id"] == 99
    assert record["controller_sha"] == "b" * 40
    assert record["conclusion"] == ("failure" if outcome == "skipped" else outcome)
    if live and outcome == "failure":
        with pytest.raises(ValueError, match="outcome mismatch"):
            run_history.read_run(REPO, 42, 1, **{**options, "build_outcome": "success"})


def test_main_build_outcome_is_independent_of_title():
    """Resolve the MAIN build outcome from native evidence rather than the run title."""
    native = producer(head_branch="main", display_title="CI — MAIN", conclusion="failure")
    job = {
        "name": "Build and test",
        "id": 99,
        "run_id": 42,
        "run_attempt": 1,
        "status": "completed",
        "conclusion": "failure",
        "completed_at": native["updated_at"],
        "steps": [
            {
                "name": "Execute selected job",
                "conclusion": "success",
                "completed_at": native["updated_at"],
            },
            {"name": "Store build and context", "conclusion": "failure"},
        ],
    }
    resolved = run_history.completed_build(
        REPO, native, api=lambda *args: {"jobs": [job], "total_count": 1}
    )
    assert resolved["conclusion"] == "success"
    assert resolved["execution_outcome"] == "success"
