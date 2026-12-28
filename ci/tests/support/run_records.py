"""Example native run responses and retained controller request files."""

import json
from pathlib import Path

import pytest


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


def write_request(root: Path, **changes) -> None:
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
    pytest.fail("Local or already retained request must not be downloaded")
