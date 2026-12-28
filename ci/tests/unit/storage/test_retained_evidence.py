"""
---
kind: tests
component: run-record
purpose: Verify retained build reports, hashes, outcomes and historical job paths.
tests:
  - ci/ci_tools/storage/run_record.py
  - ci/ci_tools/storage/run_history.py
  - ci/ci_tools/storage/evidence.py
context:
  architecture: ci/docs/architecture/publication.md
---
"""

import json

import pytest

from ci.ci_tools.storage import run_history
from ci.tests.support.run_records import REPO, no_download, producer


def test_native_job_record_verifies_provenance_and_hash(tmp_path):
    """Retain aggregate job evidence, not invented individual task outcomes."""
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


@pytest.mark.parametrize("native", [False, True])
@pytest.mark.parametrize("change", ["none", "schema", "producer", "outcome", "checksum"])
def test_shared_manifest_validation(tmp_path, native, change):
    """hosted-publication-04: Reject inconsistent manifest or report evidence for either schema."""
    from ci.ci_tools.storage.evidence import RetainedReport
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
    retained = RetainedReport.read(tmp_path)
    if change == "none":
        assert retained.manifest(successful=True) == manifest
    else:
        with pytest.raises(ValueError):
            retained.manifest(successful=True)


def test_failed_evidence_is_valid_for_storage_not_publication(tmp_path):
    """hosted-publication-04: Preserve verified failure without authorizing publication."""
    from ci.ci_tools.storage.evidence import RetainedReport
    from ci.ci_tools.storage.manifest import write_manifest

    (tmp_path / "job.json").write_text(json.dumps({"passed": False}))
    manifest = write_manifest(tmp_path)
    retained = RetainedReport.read(tmp_path)
    assert retained.manifest() == manifest
    with pytest.raises(ValueError):
        retained.manifest(successful=True)


@pytest.mark.parametrize("local", [False, True])
@pytest.mark.parametrize(
    "conclusion,outcome,code,verified",
    [
        ("success", "success", 7, False),
        ("failure", "failure", 0, False),
        ("success", "success", 0, True),
        ("failure", "failure", 7, True),
        ("success", None, 7, False),
        ("failure", None, 0, True),
    ],
)
def test_retained_job_outcome_validation(
    tmp_path, monkeypatch, conclusion, outcome, code, verified, local
):
    """hosted-publication-04, hosted-publication-05: Verify known execution outcomes."""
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
        "exit_code": code,
        "passed": code == 0,
    }
    (tmp_path / "job.json").write_text(json.dumps(evidence))
    write_manifest(tmp_path)
    native = producer(conclusion=conclusion, execution_outcome=outcome)
    monkeypatch.setattr(run_history, "download_group", no_download)
    transfer = None if local else {"name": "report"}
    checked = run_history.AttemptEvidence.read(
        tmp_path, native, REPO, local=local, transfer=transfer
    )
    record, error = checked.record, checked.error
    assert checked.transfer == transfer
    assert record["conclusion"] == conclusion
    assert record["build_evidence"] == ("verified" if verified else "invalid")
    if verified:
        assert error is None
        assert record["build"]["exit_code"] == code
    else:
        assert error == "Build outcome mismatch"
        assert record["build"] is None


@pytest.mark.parametrize(
    "recorded_path",
    [".ci/pr.yml", "job.pr.yml", "ci/jobs/pr.yml", "job.yml", "old/location/build.yml"],
)
def test_recorded_job_path_is_metadata(tmp_path, recorded_path):
    """hosted-publication-04: Keep a historical YAML filename without opening it."""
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
        "exit_code": 7,
        "passed": False,
        "request_file": recorded_path,
    }
    (tmp_path / "job.json").write_text(json.dumps(evidence))
    write_manifest(tmp_path)
    assert not (tmp_path / recorded_path).exists()
    assert run_history.build_record(tmp_path, producer(), REPO)["request_file"] == recorded_path


@pytest.mark.parametrize(
    "recorded_path",
    ["../job.yml", "/job.yml", "ci/../job.yml", "ci//job.yml", "ci/./job.yml", "job.sh", 42, []],
)
def test_invalid_recorded_job_path(tmp_path, recorded_path):
    """hosted-publication-04: Reject malformed or unsafe recorded filenames."""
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
        "exit_code": 7,
        "passed": False,
        "request_file": recorded_path,
    }
    (tmp_path / "job.json").write_text(json.dumps(evidence))
    write_manifest(tmp_path)
    with pytest.raises(ValueError, match="Invalid recorded request file"):
        run_history.build_record(tmp_path, producer(), REPO)


@pytest.mark.parametrize(
    "path,code,expected",
    [
        (".ci/main.yml", 0, True),
        ("ci/main-job.yml", 0, True),
        ("ci/jobs/main.yml", 0, True),
        (".ci/main.yml", 1, False),
        (".ci/pr.yml", 0, False),
        ("job.dev.yml", 0, False),
        ("unknown/main.yml", 0, False),
        (None, 0, False),
        ([], 0, False),
    ],
)
def test_retained_main_job_qualification(tmp_path, path, code, expected):
    """hosted-publication-04: Only a successful recorded MAIN job qualifies as full native evidence."""
    from ci.ci_tools.storage.evidence import RetainedReport

    (tmp_path / "job.json").write_text(json.dumps({"request_file": path, "exit_code": code}))
    assert RetainedReport.read(tmp_path).is_main_job is expected
