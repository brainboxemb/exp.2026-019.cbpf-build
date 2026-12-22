"""Verify compact run metadata and preservation of failed native attempts.

---
kind: tests
component: run-record
purpose: "Verify compact run metadata and preservation of failed native attempts."
context:
  architecture: ci/docs/architecture/publication.md
---
"""

import pytest

from ci.ci_tools.planning.run_record import compact_build, native_record, test_counts as parse_counts
from ci.ci_tools.adapters import run_history

REPO = "owner/repo"


def producer(**overrides):
    return {"id": 42, "run_attempt": 1, "run_number": 12,
            "status": "completed", "conclusion": "failure",
            "repository": {"full_name": REPO}, "head_repository": {"full_name": REPO},
            "path": ".github/workflows/ci.yml", "event": "push", "head_sha": "a" * 40,
            "run_started_at": "2026-12-21T09:00:00Z", "updated_at": "2026-12-21T09:00:05Z",
            **overrides}


def test_missing_report_does_not_invent_test_results(monkeypatch):
    monkeypatch.setattr(run_history, "read_run", lambda *args: producer())
    monkeypatch.setattr(run_history, "download_group", lambda *args, **kwargs: None)
    value = run_history.prepare_run(REPO, 42, 1)
    assert value["conclusion"] == "failure"
    assert value["build"] is None
    assert value["build_evidence"] == "unavailable"


def test_use_validated_build_without_another_download(monkeypatch):
    monkeypatch.setattr(run_history, "read_run", lambda *args: producer(conclusion="success"))
    def unexpected(*args, **kwargs):
        pytest.fail("No duplicate download")
    monkeypatch.setattr(run_history, "download_group", unexpected)
    build = {"tasks": [], "timing_s": {"total": 0.1}, "tests": None}
    public = {"repository": REPO, "run_id": 42, "attempt": 1, "run_number": 12,
              "revision": "a" * 40, "build": build}
    assert run_history.prepare_run(REPO, 42, 1, prepared_publication=public)["build"] == {
        "revision": "a" * 40, **build}
    public["attempt"] = 2
    with pytest.raises(ValueError, match="identify"):
        run_history.prepare_run(REPO, 42, 1, prepared_publication=public)


@pytest.mark.parametrize("changes", [{"status": "in_progress"}, {"updated_at": "2026-12-20T09:00:00Z"},
    {"run_attempt": 0}, {"head_sha": "wrong"}, {"path": "other"}])
def test_invalid_native_record(changes):
    with pytest.raises(ValueError):
        native_record(producer(**changes), REPO)


def test_compact_build_omits_raw_metadata():
    data = {"results": [{"task": "ci-unit", "status": "failed", "duration_s": 0.5,
                        "reason": "internal file path"}], "timing_s": {"total": 1.0, "private": 3},
            "metadata": {"secret": "not for generated history"}}
    compact = compact_build(data, None)
    assert compact == {"tasks": [{"task": "ci-unit", "status": "failed", "duration_s": 0.5}],
                       "timing_s": {"total": 1.0}, "tests": None}


def test_invalid_test_counts_rejected():
    with pytest.raises(ValueError):
        parse_counts({"suites": [{"task": "ci-unit", "evidence": "passed",
                                  "counts": {"passed": -1, "failed": 0, "errors": 0, "skipped": 0}}]})


def test_native_job_record_verifies_provenance_and_hash(tmp_path):
    """Retain aggregate job evidence, not invented individual task outcomes."""
    import json
    from ci.ci_tools.reporting.manifest import write_manifest

    evidence = {"schema_version": 1, "engine": "woodpecker", "repository": REPO,
                "run_id": "42", "run_attempt": "1", "event": "push",
                "revision": "a" * 40, "workflows": ["tests"], "parameters": {"PRIVATE": "value"},
                "exit_code": 7, "passed": False, "duration_s": 0.3,
                "total_s": 0.4, "test_counts": None}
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
    record = native_record(producer(head_branch="dev", created_at="2026-12-21T08:59:59Z"),
                           REPO, {"workflows": ["tests"]})
    assert record["head_branch"] == "dev"
    assert record["created_at"] == "2026-12-21T08:59:59Z"
    assert record["url"].endswith("/actions/runs/42/attempts/1")
    assert record["build_evidence"] == "verified"
    assert record["build"] == {"workflows": ["tests"]}
    with pytest.raises(ValueError):
        native_record(producer(), REPO, {}, evidence_invalid=True)


