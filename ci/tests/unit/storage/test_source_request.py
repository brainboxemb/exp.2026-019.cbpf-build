"""
---
kind: tests
component: run-record
purpose: Validate structured source requests and reuse the exact report download.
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
from ci.tests.support.run_records import REPO, no_download, producer, write_request


@pytest.mark.parametrize("title", ["CI — PR #7", "CI — PR #999 — custom", "presentation changed"])
def test_source_request_is_independent_of_title(tmp_path, monkeypatch, title):
    """sys05-13: The visible title is not a source identity field."""
    write_request(tmp_path)
    monkeypatch.setattr(run_record, "download_group", no_download)
    native = producer(
        event="workflow_dispatch",
        head_branch="commands",
        head_sha="b" * 40,
        display_title=title,
    )
    resolved = run_record.requested_source(native, REPO, source=tmp_path)
    assert resolved["head_sha"] == "a" * 40
    assert resolved["requested_pr"] == 7


@pytest.mark.parametrize(
    "changes",
    [
        {"repository": "other/repo"},
        {"run_id": 43},
        {"attempt": 2},
        {"controller_sha": "c" * 40},
        {"head_sha": "invalid"},
        {"head_branch": "commands"},
        {"requested_pr": 0},
        {"requested_pr": True},
    ],
)
def test_invalid_structured_request_is_refused(tmp_path, changes):
    """Reject structured source requests with invalid trusted identity."""
    write_request(tmp_path, **changes)
    native = producer(
        event="workflow_dispatch",
        head_branch="commands",
        head_sha="b" * 40,
        display_title="CI — PR #7",
    )
    with pytest.raises(ValueError, match="Invalid trusted source request"):
        run_record.requested_source(native, REPO, source=tmp_path)


def test_recovery_reuses_one_report_download(tmp_path, monkeypatch):
    """Reuse the exact report download when resolving source identity and build evidence."""
    native = producer(
        event="workflow_dispatch",
        head_branch="commands",
        head_sha="b" * 40,
        display_title="CI — PR #7",
    )
    calls = []

    def download(repository, run, attempt, group, source):
        calls.append((repository, run, attempt, group))
        write_request(source)
        return {"name": "build-report-42-1", "downloaded_bytes": 100}

    monkeypatch.setattr(run_record, "download_group", download)
    monkeypatch.setattr(run_history, "download_group", no_download)
    transfers = []
    resolved = run_record.requested_source(native, REPO, source=tmp_path, transfers=transfers)
    evidence = run_history.AttemptEvidence.read(tmp_path, resolved, REPO, transfer=transfers[0])
    assert calls == [(REPO, 42, 1, "report")]
    assert evidence.transfer == transfers[0]
    assert evidence.error is None
    assert evidence.record["head_sha"] == "a" * 40
    assert evidence.record["build_evidence"] == "unavailable"
