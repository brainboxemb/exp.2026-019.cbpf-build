"""
---
kind: tests
component: hosted-publication
purpose: Verify website and PR build-target selection without Git or artifact writes.
tests: [ci/ci_tools/publication/hosted_publication.py, ci/ci_tools/storage/build_output.py]
context:
  architecture: ci/docs/architecture/publication.md
---
"""

from datetime import UTC, datetime

import pytest

from ci.ci_tools.publication import hosted_publication as adapter
from ci.ci_tools.storage import build_output

REPO = "owner/repo"
REV = "a" * 40


def native(**changes):
    now = datetime.now(UTC).isoformat()
    return {
        "id": 42,
        "run_attempt": 1,
        "run_number": 12,
        "status": "completed",
        "conclusion": "success",
        "repository": {"full_name": REPO},
        "head_repository": {"full_name": REPO},
        "path": ".github/workflows/ci.yml",
        "event": "push",
        "head_sha": REV,
        "head_branch": "dev",
        "run_started_at": now,
        "updated_at": now,
        **changes,
    }


def test_pr_publication_requires_explicit_request():
    """sys06-11: Publish successful PR output only on an explicit request."""
    producer = native(event="pull_request", head_branch="feature/topic")
    metadata = {
        "publication_environment": "test",
        "publication_policy": "report",
        "ref": "refs/pull/5/merge",
    }
    assert adapter.select_publication(producer, metadata, explicit=False) is None
    assert adapter.select_publication(producer, metadata, explicit=True).directory == "test/pr-5"
    assert adapter.select_publication(native(conclusion="failure"), metadata, explicit=True) is None


def test_permanent_publication_must_match_branch():
    """Reject publication when the requested environment differs from the producer branch."""
    with pytest.raises(ValueError, match="differs"):
        adapter.select_publication(
            native(),
            {"publication_environment": "main", "publication_policy": "full"},
            explicit=False,
        )


@pytest.mark.parametrize("state,expected", [("open", "build/pr-7"), ("closed", None)])
def test_resolve_explicit_pr(monkeypatch, state, expected):
    """hosted-publication-02: Only the current open PR receives output."""
    pr = {
        "number": 7,
        "state": state,
        "base": {"ref": "dev", "repo": {"full_name": REPO}},
        "head": {"ref": "feature/test", "sha": REV, "repo": {"full_name": REPO}},
    }
    monkeypatch.setattr(build_output, "gh_json", lambda *args: pr)
    producer = native(event="workflow_dispatch", head_branch="feature/test")
    record = {"build": {"pr": 7}}
    if expected is None:
        with pytest.raises(ValueError, match="closed"):
            build_output.target_branch(REPO, producer, record)
    else:
        assert build_output.target_branch(REPO, producer, record) == expected
