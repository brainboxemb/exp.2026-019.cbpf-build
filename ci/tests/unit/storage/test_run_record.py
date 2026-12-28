"""
---
kind: tests
component: run-record
purpose: Validate compact run records, identity and counts.
tests:
  - ci/ci_tools/storage/run_record.py
  - ci/ci_tools/storage/run_history.py
  - ci/ci_tools/storage/evidence.py
context:
  architecture: ci/docs/architecture/publication.md
---
"""

import pytest

from ci.ci_tools.storage.run_record import compact_build, native_record
from ci.ci_tools.storage.run_record import test_counts as parse_counts
from ci.tests.support.run_records import REPO, producer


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
    """Reject invalid native run identity and metadata."""
    with pytest.raises(ValueError):
        native_record(producer(**changes), REPO)


def test_compact_build_omits_raw_metadata():
    """Keep only recognized build evidence fields in the compact record."""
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
    """Reject invalid native test counts."""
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


def test_run_record_native_identity_and_verified_job():
    """sys06-03: Retain native identity and distinguish verified results from unknown evidence."""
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
