"""
---
kind: tests
component: run-record
purpose: "Verify compact run metadata and preservation of failed native attempts."
tests:
  - ci/ci_tools/storage/run_record.py
  - ci/ci_tools/storage/run_history.py
  - ci/ci_tools/storage/evidence.py
context:
  architecture: ci/docs/architecture/publication.md
---
"""

import pytest

from ci.ci_tools.storage import run_history
from ci.ci_tools.storage.run_record import compact_build, native_record
from ci.ci_tools.storage.run_record import test_counts as parse_counts

REPO = "owner/repo"


def producer(**overrides):
    return {
        "id": 42,
        "run_attempt": 1,
        "run_number": 12,
        "status": "completed",
        "conclusion": "failure",
        "repository": {"full_name": REPO},
        "head_repository": {"full_name": REPO},
        "path": ".github/workflows/ci.yml",
        "event": "push",
        "head_sha": "a" * 40,
        "run_started_at": "2026-12-21T09:00:00Z",
        "updated_at": "2026-12-21T09:00:05Z",
        **overrides,
    }


def test_missing_report_does_not_invent_test_results(monkeypatch):
    monkeypatch.setattr(run_history, "read_run", lambda *args, **kwargs: producer())
    monkeypatch.setattr(run_history, "download_group", lambda *args, **kwargs: None)
    value = run_history.prepare_run(REPO, 42, 1)
    assert value["conclusion"] == "failure"
    assert value["build"] is None
    assert value["build_evidence"] == "unavailable"


def test_use_validated_build_without_another_download(monkeypatch):
    monkeypatch.setattr(run_history, "read_run", lambda *args, **kwargs: producer(conclusion="success"))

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


@pytest.mark.parametrize(
    "changes",
    [
        {"status": "in_progress"},
        {"updated_at": "2026-12-20T09:00:00Z"},
        {"run_attempt": 0},
        {"head_sha": "wrong"},
        {"path": "other"},
    ],
)
def test_invalid_native_record(changes):
    with pytest.raises(ValueError):
        native_record(producer(**changes), REPO)


def test_compact_build_omits_raw_metadata():
    data = {
        "results": [
            {
                "task": "ci-unit",
                "status": "failed",
                "duration_s": 0.5,
                "reason": "internal file path",
            }
        ],
        "timing_s": {"total": 1.0, "private": 3},
        "metadata": {"secret": "not for generated history"},
    }
    compact = compact_build(data, None)
    assert compact == {
        "tasks": [{"task": "ci-unit", "status": "failed", "duration_s": 0.5}],
        "timing_s": {"total": 1.0},
        "tests": None,
    }


def test_invalid_test_counts_rejected():
    with pytest.raises(ValueError):
        parse_counts(
            {
                "suites": [
                    {
                        "task": "ci-unit",
                        "evidence": "passed",
                        "counts": {"passed": -1, "failed": 0, "errors": 0, "skipped": 0},
                    }
                ]
            }
        )


def test_native_job_record_verifies_provenance_and_hash(tmp_path):
    """Retain aggregate job evidence, not invented individual task outcomes."""
    import json

    from ci.ci_tools.storage.manifest import write_manifest

    evidence = {
        "schema_version": 1,
        "engine": "woodpecker",
        "repository": REPO,
        "run_id": "42",
        "run_attempt": "1",
        "event": "push",
        "revision": "a" * 40,
        "workflows": ["tests"],
        "parameters": {"PRIVATE": "value"},
        "exit_code": 7,
        "passed": False,
        "duration_s": 0.3,
        "total_s": 0.4,
        "test_counts": None,
    }
    path = tmp_path / "job.json"
    path.write_text(json.dumps(evidence))
    write_manifest(tmp_path)
    result = run_history.build_record(tmp_path, producer(), REPO)
    assert result["exit_code"] == 7
    assert result["workflows"] == ["tests"]
    assert "tasks" not in result and "parameters" not in result
    path.write_text(json.dumps({**evidence, "duration_s": 0.2}))
    with pytest.raises(ValueError):
        run_history.build_record(tmp_path, producer(), REPO)


def test_run_record_native_identity_and_verified_job():
    """sys-02: Retain native identity and distinguish verified results from unknown evidence."""
    record = native_record(
        producer(head_branch="dev", created_at="2026-12-21T08:59:59Z"),
        REPO,
        {"workflows": ["tests"]},
    )
    assert record["head_branch"] == "dev"
    assert record["created_at"] == "2026-12-21T08:59:59Z"
    assert record["url"].endswith("/actions/runs/42/attempts/1")
    assert record["build_evidence"] == "verified"
    assert record["build"] == {"workflows": ["tests"]}
    with pytest.raises(ValueError):
        native_record(producer(), REPO, {}, evidence_invalid=True)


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


@pytest.mark.parametrize("native", [False, True])
@pytest.mark.parametrize("change", ["none", "schema", "producer", "outcome", "checksum"])
def test_shared_manifest_validation(tmp_path, native, change):
    """hosted-publication-04: Reject inconsistent manifest or report evidence for either schema."""
    import json

    from ci.ci_tools.storage.evidence import read_evidence, verify_manifest
    from ci.ci_tools.storage.manifest import write_manifest

    name = "job.json" if native else "run.json"
    metadata = {"revision": "a" * 40, "repository": REPO}
    report = {**metadata, "passed": True} if native else {"metadata": metadata, "passed": True}
    (tmp_path / name).write_text(json.dumps(report))
    manifest = write_manifest(tmp_path)
    if change == "schema":
        manifest["schema_version"] = 99
    elif change == "producer":
        manifest["producer"] = {}
    elif change == "outcome":
        manifest["passed"] = False
    elif change == "checksum":
        manifest["files"][name]["sha256"] = "0" * 64
    (tmp_path / "manifest.json").write_text(json.dumps(manifest))
    args = read_evidence(tmp_path)
    if change == "none":
        assert verify_manifest(tmp_path, *args, successful=True) == manifest
    else:
        with pytest.raises(ValueError):
            verify_manifest(tmp_path, *args, successful=True)


def test_failed_evidence_is_valid_for_storage_not_publication(tmp_path):
    """hosted-publication-04: Preserve verified failure without authorizing publication."""
    import json

    from ci.ci_tools.storage.evidence import read_evidence, verify_manifest
    from ci.ci_tools.storage.manifest import write_manifest

    (tmp_path / "job.json").write_text(json.dumps({"passed": False}))
    manifest = write_manifest(tmp_path)
    args = read_evidence(tmp_path)
    assert verify_manifest(tmp_path, *args) == manifest
    with pytest.raises(ValueError):
        verify_manifest(tmp_path, *args, successful=True)


@pytest.mark.parametrize("outcome", ["success", "failure", "skipped"])
@pytest.mark.parametrize("live", [True, False])
def test_combined_job_preserves_execution_outcome(monkeypatch, outcome, live):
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
    record = native_record(run_history.read_run(REPO, 42, 1, **options), REPO)
    assert record["head_sha"] == "a" * 40
    assert record["build_job_id"] == 99
    assert record["controller_sha"] == "b" * 40
    assert record["conclusion"] == ("failure" if outcome == "skipped" else outcome)
    if live and outcome == "failure":
        with pytest.raises(ValueError, match="outcome mismatch"):
            run_history.read_run(REPO, 42, 1, build_job=True, build_outcome="success")
