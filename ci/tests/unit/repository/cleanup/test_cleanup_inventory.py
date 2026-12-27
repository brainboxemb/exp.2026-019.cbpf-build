"""
---
kind: tests
component: cleanup
purpose: Verify cleanup inventory and generated snapshot checks using simulated GitHub responses.
tests: [ci/ci_tools/repository/cleanup/operation.py]
context:
  architecture: ci/docs/architecture/execution.md
  requirements: ci/docs/design/cleanup.yml
---
"""

# Check the cleanup package's inventory, pagination and snapshot validation without
# executing Git deletion. Supply GitHub API data and inspect the resulting decisions.

import json
from datetime import UTC
from unittest.mock import patch

import pytest

from ci.ci_tools.repository.cleanup.operation import pages
from ci.tests.support.repository import REPO, REV, branch, pull


def test_pagination():
    """cleanup-01: Read the complete paginated pull request inventory."""
    with patch(
        "ci.ci_tools.repository.cleanup.operation.gh_json", side_effect=[[{}] * 100, [{}]]
    ) as api:
        assert len(pages("repos/owner/repo/pulls?state=all")) == 101
        assert api.call_count == 2


@pytest.mark.parametrize(
    "old,protected,active,valid,eligible",
    [
        (True, False, False, True, True),
        (False, False, False, True, True),
        (True, True, False, True, False),
        (True, False, True, True, False),
        (True, False, False, False, False),
    ],
)
def test_explicit_run_retention(old, protected, active, valid, eligible):
    """cleanup-01: remove verified retired run snapshots using the observed ref SHA."""
    import base64
    from datetime import datetime, timedelta

    from ci.ci_tools.repository.cleanup.operation import inspect

    name, sha = "runs/42-1", "a" * 40
    record = {
        "schema_version": 1,
        "repository": REPO,
        "run_id": 42 if valid else 7,
        "attempt": 1,
        "updated_at": (datetime.now(UTC) - timedelta(days=31 if old else 1)).isoformat(),
    }
    content = base64.b64encode(json.dumps(record).encode()).decode()
    commit = {"sha": sha, "parents": [], "commit": {"message": f"Update {name} snapshot"}}
    pulls = [pull(name, state="open", merged=False)] if active else []
    with (
        patch(
            "ci.ci_tools.repository.cleanup.operation.pages",
            side_effect=[[branch(name, sha, protected)], pulls],
        ),
        patch(
            "ci.ci_tools.repository.cleanup.operation.gh_json",
            side_effect=[
                {"full_name": REPO, "default_branch": "main"},
                commit,
                {"encoding": "base64", "content": content},
            ],
        ),
    ):
        (decision,) = inspect(REPO)
    assert decision.eligible is eligible
    assert decision.sha == sha


@pytest.mark.parametrize("state,eligible", [("open", False), ("closed", True)])
def test_closed_pr_build_cleanup(state, eligible):
    """cleanup-01: Build output for closed PRs is removable only after snapshot verification."""
    import base64

    from ci.ci_tools.repository.cleanup.operation import inspect

    name, sha = "build/pr-1", "a" * 40
    record = {"schema_version": 1, "repository": REPO, "target": name}
    commit = {"sha": sha, "parents": [], "commit": {"message": f"Update {name} snapshot"}}
    payload = {
        "encoding": "base64",
        "content": base64.b64encode(json.dumps(record).encode()).decode(),
    }
    with (
        patch(
            "ci.ci_tools.repository.cleanup.operation.pages",
            side_effect=[[branch(name, sha)], [pull("topic", state=state)]],
        ),
        patch(
            "ci.ci_tools.repository.cleanup.operation.gh_json",
            side_effect=[{"full_name": REPO, "default_branch": "main"}, commit, payload],
        ),
    ):
        (decision,) = inspect(REPO)
    assert decision.eligible is eligible


@pytest.mark.parametrize(
    "state,protected,valid,eligible",
    [
        ("open", False, True, False),
        ("closed", False, True, True),
        ("closed", True, True, False),
        ("closed", False, False, False),
    ],
)
def test_closed_pr_doc_cleanup(state, protected, valid, eligible):
    """cleanup-01: Keep open and protected PR docs; delete only generated closed PR docs."""
    from ci.ci_tools.repository.cleanup.operation import inspect

    name, sha = "doc/pr-1", "a" * 40
    message = f"Update {name} snapshot\n\nRepository: {REPO if valid else 'other/repo'}"
    commit = {"sha": sha, "parents": [], "commit": {"message": message}}
    payload = {"type": "file", "encoding": "base64", "content": "e30="}
    with (
        patch(
            "ci.ci_tools.repository.cleanup.operation.pages",
            side_effect=[[branch(name, sha, protected)], [pull("topic", state=state)]],
        ),
        patch(
            "ci.ci_tools.repository.cleanup.operation.gh_json",
            side_effect=[{"full_name": REPO, "default_branch": "main"}, commit, payload],
        ),
    ):
        (decision,) = inspect(REPO)
    assert decision.eligible is eligible


@pytest.mark.parametrize("name", ["build/pr-1", "doc/pr-1", "runs/42-1"])
@pytest.mark.parametrize("protection", ["default", "protected", "open"])
def test_protected_snapshot_never_needs_file_checks(name, protection):
    """cleanup-01: Protection takes precedence over every generated branch check."""
    from ci.ci_tools.repository.cleanup.operation import inspect

    default = name if protection == "default" else "main"
    pulls = [pull("topic")]
    if protection == "open":
        pulls.append(pull(name, state="open", merged=False))
    branches = [branch(name, REV, protected=protection == "protected")]
    with (
        patch("ci.ci_tools.repository.cleanup.operation.pages", side_effect=[branches, pulls]),
        patch(
            "ci.ci_tools.repository.cleanup.operation.gh_json",
            return_value={"full_name": REPO, "default_branch": default},
        ) as api,
    ):
        (decision,) = inspect(REPO)
    assert not decision.eligible
    assert api.call_count == 1
