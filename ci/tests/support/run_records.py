"""
---
kind: test_support
component: run-record-fixtures
purpose: Provide example native run responses and retained controller request files.
subject: ci/tests
context:
  architecture: ci/docs/architecture/publication.md
---
"""

import json
from pathlib import Path

import pytest

REPO = "owner/repo"


def producer(**overrides):
    """Return native GitHub run metadata with test-specific overrides."""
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


def write_request(root: Path, **changes) -> None:
    """Write the retained controller source request with test-specific overrides."""
    path = root / "reports/request.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "repository": REPO,
                "run_id": 42,
                "attempt": 1,
                "controller_sha": "b" * 40,
                "head_sha": "a" * 40,
                "head_branch": "feature/topic",
                "requested_pr": 7,
                **changes,
            }
        )
    )


def no_download(*args, **kwargs):
    """Fail if an already available report is downloaded again."""
    pytest.fail("Local or already retained request must not be downloaded")
