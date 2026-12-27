"""
---
kind: tests
component: hosted-publication
purpose: Store completed and failed build attempts and keep their source identities separate.
tests: [ci/ci_tools/storage/hosted.py, ci/ci_tools/storage/run_history.py]
context:
  architecture: ci/docs/architecture/publication.md
  requirements: ci/docs/design/hosted-publication.yml
---
"""

import json

import pytest

from ci.ci_tools.storage import hosted
from ci.ci_tools.storage.manifest import write_manifest
from ci.tests.support.hosted_runs import (
    expect_current_dev,
    expect_dev_run,
    legacy_publication_files,
)


def test_failed_native_run_is_recorded_without_build_products(mock_ci):
    """hosted-publication-01: Retain a failed attempt even when no artifacts were produced."""
    repo, rev = mock_ci.repository, mock_ci.revision
    mock_ci.expect_gh(
        "api",
        f"repos/{repo}/actions/runs/42/attempts/1",
        response=mock_ci.completed_run() | {"conclusion": "failure"},
    )
    mock_ci.expect_gh("api", f"repos/{repo}/git/ref/heads/dev", response={"object": {"sha": rev}})
    for group in ("report", "documentation", "products", "context", "diagnostics"):
        mock_ci.expect_missing_artifact(group)
    before = mock_ci.refs().splitlines()
    result = hosted.BuildStorage(repo, 42, 1, mock_ci.root / "output").run()
    assert result["status"] == "success", result
    assert set(result["snapshots"]) == {"build/dev"}
    assert result["artifacts"] == []
    record = json.loads(mock_ci.git(mock_ci.remote, "show", "build/dev:record.json"))
    assert record["conclusion"] == "failure"
    assert record["build"] is None
    assert [
        line for line in mock_ci.refs().splitlines() if not line.startswith("build/dev ")
    ] == before
    assert not mock_ci.native_calls


def test_invalid_report_still_records_native_failure(mock_ci):
    """hosted-publication-04: A corrupt downloaded ZIP must not hide a completed attempt."""
    repo, rev = mock_ci.repository, mock_ci.revision
    mock_ci.expect_gh(
        "api",
        f"repos/{repo}/actions/runs/42/attempts/1",
        response=mock_ci.completed_run() | {"conclusion": "failure"},
    )
    expect_current_dev(mock_ci)
    name = "build-report-42-1"
    mock_ci.expect_gh(
        "api",
        f"repos/{repo}/actions/runs/42/artifacts?name={name}&per_page=100",
        response={"total_count": 1, "artifacts": [{"id": 1, "name": name, "expired": False}]},
    )
    mock_ci.expect_gh("api", f"repos/{repo}/actions/artifacts/1/zip", response=b"corrupt report")
    for group in ("documentation", "products", "context", "diagnostics"):
        mock_ci.expect_missing_artifact(group)
    before = mock_ci.refs().splitlines()
    result = hosted.BuildStorage(repo, 42, 1, mock_ci.root / "output").run()
    assert result["status"] == "failed"
    assert result["error"] == "File is not a zip file"
    assert set(result["snapshots"]) == {"build/dev"}
    record = json.loads(mock_ci.git(mock_ci.remote, "show", "build/dev:record.json"))
    assert record["head_sha"] == rev
    assert record["conclusion"] == "failure"
    assert record["build_evidence"] == "invalid" and record["build"] is None
    assert [
        line for line in mock_ci.refs().splitlines() if not line.startswith("build/dev ")
    ] == before


def test_build_attempt_objects_keep_exact_sources(mock_ci):
    """hosted-publication-02, hosted-publication-04: Keep and recheck each attempt's own SHA."""
    repo, rev = mock_ci.repository, mock_ci.revision
    first_source = mock_ci.root / "first"
    second_source = mock_ci.root / "second"
    legacy_publication_files(first_source, revision=rev)
    expect_dev_run(mock_ci, event="push")
    expect_current_dev(mock_ci)
    first_transfers = []
    first = hosted.BuildAttempt.read(repo, 42, 1, first_source, first_transfers, local=True)
    first.require_complete()
    first.verify_target()

    newer = mock_ci.advance_branch("dev")
    legacy_publication_files(second_source, revision=newer)
    path = second_source / "run.json"
    evidence = json.loads(path.read_text())
    evidence["metadata"]["run_id"] = "43"
    path.write_text(json.dumps(evidence))
    write_manifest(second_source)
    mock_ci.expect_gh(
        "api",
        f"repos/{repo}/actions/runs/43/attempts/1",
        response=mock_ci.completed_run(run=43) | {"event": "push", "head_sha": newer},
    )
    second_transfers = []
    second = hosted.BuildAttempt.read(repo, 43, 1, second_source, second_transfers, local=True)
    second.require_complete()
    second.verify_target()
    assert first.record["run_id"] == 42
    assert first.record["head_sha"] == rev
    assert second.record["run_id"] == 43
    assert second.record["head_sha"] == newer
    assert first.source == first_source
    assert second.source == second_source
    assert first.target == second.target == "build/dev"
    assert first_transfers == second_transfers == []
    with pytest.raises(ValueError, match="Integrated source changed"):
        first.verify_target()
