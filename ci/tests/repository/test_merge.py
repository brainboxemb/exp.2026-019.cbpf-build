"""
---
kind: tests
component: merge
purpose: "Verify the real merge entry point without writing to GitHub."
tests:
  - ci/ci_tools/repository/merge/operation.py
context:
  architecture: ci/docs/architecture/execution.md
---
"""

from unittest.mock import patch

import pytest

from ci.ci_tools.reporting.recorder import RunRecorder
from ci.ci_tools.repository.merge.operation import merge_pr


def ready_pr(**overrides):
    return {
        "number": 1,
        "headRefName": "feature/example",
        "baseRefName": "dev",
        "headRefOid": "a" * 40,
        "isCrossRepository": False,
        "state": "OPEN",
        "isDraft": False,
        "mergeable": "MERGEABLE",
        "statusCheckRollup": [
            {
                "name": "Build and test",
                "workflowName": "CI",
                "status": "COMPLETED",
                "conclusion": "SUCCESS",
            }
        ],
        **overrides,
    }


@pytest.mark.parametrize(
    "source,target,method",
    [
        ("feature/example", "dev", "squash"),
        ("dev", "main", "merge"),
    ],
)
def test_merge_method(tmp_path, source, target, method):
    """sys03-03, sys03-05: Apply the allowed merge method and return the resulting commit."""
    recorder = RunRecorder(tmp_path / "run")
    with patch(
        "ci.ci_tools.repository.merge.operation.gh_json",
        side_effect=[
            ready_pr(headRefName=source, baseRefName=target),
            {"merged": True, "sha": "b" * 40},
        ],
    ) as gh:
        result = merge_pr("owner/repo", 1, recorder, dry_run=False)
    assert result["method"] == method
    assert result["merge_sha"] == "b" * 40
    assert gh.call_args.args == (
        "api",
        "--method",
        "PUT",
        "repos/owner/repo/pulls/1/merge",
        "-f",
        "sha=" + "a" * 40,
        "-f",
        "merge_method=" + method,
    )


@pytest.mark.parametrize(
    "changes",
    [
        {"baseRefName": "main"},
        {"headRefName": "dev", "baseRefName": "main", "isCrossRepository": True},
        {"isDraft": True},
        {"state": "CLOSED"},
        {"mergeable": "UNKNOWN"},
        {"headRefName": "dev", "baseRefName": "main", "statusCheckRollup": []},
        {
            "headRefName": "dev",
            "baseRefName": "main",
            "statusCheckRollup": [
                {
                    "name": "Build and test",
                    "workflowName": "CI",
                    "status": "COMPLETED",
                    "conclusion": "FAILURE",
                }
            ],
        },
    ],
)
def test_refused_merge_never_writes(tmp_path, changes):
    """sys03-03, sys03-04: Reject an ineligible pull request without issuing a merge request."""
    with (
        patch(
            "ci.ci_tools.repository.merge.operation.gh_json", return_value=ready_pr(**changes)
        ) as gh,
        pytest.raises(ValueError),
    ):
        merge_pr("owner/repo", 1, RunRecorder(tmp_path / "run"), dry_run=False)
    assert gh.call_count == 1


def test_dry_run_never_writes(tmp_path):
    """sys03-01: Check merge eligibility without changing branches."""
    with patch("ci.ci_tools.repository.merge.operation.gh_json", return_value=ready_pr()) as gh:
        result = merge_pr("owner/repo", 1, RunRecorder(tmp_path / "run"), dry_run=True)
        assert result["method"] == "squash"
        assert gh.call_count == 1


def test_expected_head_prevents_stale_merge(tmp_path):
    """sys03-04: Refuse a merge when the expected source commit differs."""
    with (
        patch("ci.ci_tools.repository.merge.operation.gh_json", return_value=ready_pr()) as gh,
        pytest.raises(ValueError, match="head changed"),
    ):
        merge_pr(
            "owner/repo",
            1,
            RunRecorder(tmp_path / "run"),
            dry_run=False,
            expected_head="b" * 40,
        )
    assert gh.call_count == 1


def test_dev_merge_without_automatic_check(tmp_path):
    """sys03-02: Explicit DEV merge does not require the old automatic build check."""
    with patch(
        "ci.ci_tools.repository.merge.operation.gh_json",
        side_effect=[
            ready_pr(statusCheckRollup=[]),
            {"merged": True, "sha": "b" * 40},
        ],
    ) as gh:
        result = merge_pr(
            "owner/repo", 1, RunRecorder(tmp_path / "run"), dry_run=False, expected_head="a" * 40
        )
    assert result["merge_sha"] == "b" * 40
    assert gh.call_count == 2
