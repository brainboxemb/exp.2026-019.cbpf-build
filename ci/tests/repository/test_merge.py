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

# Call the actual merge operation and CLI with simulated GitHub responses.
# Check eligible routes, exact candidate evidence, the requested merge method and
# source SHA, and refusal to write when evidence is stale or checks fail.

import base64
import json
from subprocess import CalledProcessError
from unittest.mock import patch

import pytest

from ci.ci_tools.cli import main
from ci.ci_tools.reporting.recorder import RunRecorder
from ci.ci_tools.repository.merge.operation import MergeOperation, merge_pr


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


def verified_build(**overrides):
    """Supply one retained successful candidate for the ready PR."""
    record = {
        "repository": "owner/repo",
        "target": "build/pr-1",
        "requested_pr": 1,
        "head_sha": "a" * 40,
        "conclusion": "success",
        "build_evidence": "verified",
        "output_evidence": "verified",
        "build": {"revision": "a" * 40, "exit_code": 0},
        **overrides,
    }
    return {"content": base64.b64encode(json.dumps(record).encode()).decode()}


@pytest.mark.parametrize(
    "source,target,method",
    [
        ("feature/example", "dev", "squash"),
        ("dev", "main", "merge"),
    ],
)
def test_merge_method(tmp_path, source, target, method):
    """sys03-03, sys03-05: Apply the allowed merge method and return the resulting commit.

    Scenario:
    - Mock an open same-repository PR at SHA a repeated 40 times, from feature/example to DEV or
      DEV to MAIN, with the required successful check.
    - Apply merge_pr; simulate GitHub returning merge SHA b repeated 40 times.
    - Expect squash or merge respectively, returned merge SHA and PUT to PR 1 with the exact source
      SHA and method.
    """
    recorder = RunRecorder(tmp_path / "run")
    with patch(
        "ci.ci_tools.repository.merge.operation.gh_json",
        side_effect=[
            ready_pr(headRefName=source, baseRefName=target),
            *([verified_build()] if target == "dev" else []),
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
        {"isCrossRepository": True},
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
    """sys03-03, sys03-04: Reject an ineligible pull request without issuing a merge request.

    Scenario:
    - Vary an otherwise ready PR: direct topic-to-MAIN, cross-repository, draft, closed, unknown
      mergeability, missing or failed MAIN check.
    - Request apply with simulated GitHub responses.
    - Expect ValueError after the initial PR read, without any further GitHub request.
    """
    with (
        patch(
            "ci.ci_tools.repository.merge.operation.gh_json", return_value=ready_pr(**changes)
        ) as gh,
        pytest.raises(ValueError),
    ):
        merge_pr("owner/repo", 1, RunRecorder(tmp_path / "run"), dry_run=False)
    assert gh.call_count == 1


def test_dry_run_never_writes(tmp_path):
    """sys03-01: Check merge eligibility without changing branches.

    Scenario:
    - Mock ready PR 1 and matching successful retained DEV build.
    - Call merge_pr with dry_run=True.
    - Expect squash in the result and no PUT request.
    """
    with patch(
        "ci.ci_tools.repository.merge.operation.gh_json",
        side_effect=[ready_pr(), verified_build()],
    ) as gh:
        result = merge_pr("owner/repo", 1, RunRecorder(tmp_path / "run"), dry_run=True)
        assert result["method"] == "squash"
    assert all("PUT" not in call.args for call in gh.call_args_list)


def test_expected_head_prevents_stale_merge(tmp_path):
    """sys03-04: Refuse a merge when the expected source commit differs.

    Scenario:
    - Mock a ready PR at SHA a repeated 40 times; request merge with expected SHA b repeated 40
      times.
    - Attempt apply.
    - Expect ValueError about the changed head after the PR read only.
    """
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
    """sys03-02: Explicit DEV merge does not require the old automatic build check.

    Scenario:
    - Mock ready PR with no automatic check, but verified retained DEV build for the current SHA;
      simulate successful squash.
    - Apply merge with expected current SHA.
    - Expect returned merge SHA b repeated 40 times and the PR read, retained-build read and merge
      request.
    """
    with patch(
        "ci.ci_tools.repository.merge.operation.gh_json",
        side_effect=[
            ready_pr(statusCheckRollup=[]),
            verified_build(),
            {"merged": True, "sha": "b" * 40},
        ],
    ) as gh:
        result = merge_pr(
            "owner/repo", 1, RunRecorder(tmp_path / "run"), dry_run=False, expected_head="a" * 40
        )
    assert result["merge_sha"] == "b" * 40
    assert gh.call_count == 3


@pytest.mark.parametrize(
    "changes",
    [
        {"head_sha": "b" * 40},
        {"target": "build/pr-2"},
        {"requested_pr": 2},
        {"repository": "other/repo"},
        {"conclusion": "failure"},
        {"build_evidence": "invalid"},
        {"output_evidence": "invalid"},
        {"build": {"revision": "b" * 40, "exit_code": 0}},
        {"build": {"revision": "a" * 40, "exit_code": 1}},
    ],
)
@pytest.mark.parametrize("dry_run", [True, False])
def test_dev_merge_refuses_wrong_or_failed_evidence(tmp_path, changes, dry_run):
    """merge-01, sys03-02: Both preview and apply require matching successful evidence.

    Scenario:
    - Start with a ready DEV PR and matching successful record. Vary head, target, PR number,
      repository, conclusion, build/output evidence, build revision or exit code.
    - Run both preview and apply for each invalid record.
    - Expect ValueError and no PUT request.
    """
    with (
        patch(
            "ci.ci_tools.repository.merge.operation.gh_json",
            side_effect=[ready_pr(), verified_build(**changes)],
        ) as gh,
        pytest.raises(ValueError),
    ):
        merge_pr("owner/repo", 1, RunRecorder(tmp_path / "run"), dry_run=dry_run)
    assert all("PUT" not in call.args for call in gh.call_args_list)


@pytest.mark.parametrize("dry_run", [True, False])
def test_local_cli_refuses_missing_dev_evidence(tmp_path, monkeypatch, dry_run):
    """merge-01, sys03-02: The local entry point cannot bypass candidate verification.

    Scenario:
    - Run local merge for PR 1, with and without --dry-run, against a mocked ready PR whose
      retained-build read fails.
    - Expect CLI exit code 1 and no PUT request.
    """
    monkeypatch.chdir(tmp_path)
    args = ["merge", "1", "--repo", "owner/repo"]
    if dry_run:
        args.append("--dry-run")
    with patch(
        "ci.ci_tools.repository.merge.operation.gh_json",
        side_effect=[ready_pr(), CalledProcessError(1, "gh")],
    ) as gh:
        assert main(args) == 1
    assert all("PUT" not in call.args for call in gh.call_args_list)


def test_merge_operation_rechecks_after_preview(tmp_path):
    """merge-01: A preview must not authorize a later merge of a changed head.

    Scenario:
    - Create a merge operation pinned to SHA a repeated 40 times. Mock a ready PR and verified
      record, then a later PR at SHA b repeated 40 times.
    - Preview successfully at the first SHA, then apply on the same operation.
    - Expect changed-head ValueError, three reads and no PUT.
    """
    operation = MergeOperation(
        "owner/repo", 1, RunRecorder(tmp_path / "run"), expected_head="a" * 40
    )
    with patch(
        "ci.ci_tools.repository.merge.operation.gh_json",
        side_effect=[ready_pr(), verified_build(), ready_pr(headRefOid="b" * 40)],
    ) as gh:
        preview = operation.run(dry_run=True)
        assert preview["head_sha"] == "a" * 40
        with pytest.raises(ValueError, match="head changed"):
            operation.run(dry_run=False)
    assert gh.call_count == 3
    assert all("PUT" not in call.args for call in gh.call_args_list)


def test_merge_operations_keep_separate_requests(tmp_path):
    """merge-01: Each operation checks its own repository, PR number and head.

    Scenario:
    - Create independent operations for owner/repo PR 1 at SHA a and other/repo PR 2 at SHA b, each
      with matching retained evidence.
    - Call check for both.
    - Expect each plan to retain its own number and SHA and the PR reads to target their respective
      repositories.
    """
    first = MergeOperation("owner/repo", 1, RunRecorder(tmp_path / "first"))
    second = MergeOperation("other/repo", 2, RunRecorder(tmp_path / "second"))
    with patch(
        "ci.ci_tools.repository.merge.operation.gh_json",
        side_effect=[
            ready_pr(),
            verified_build(),
            ready_pr(number=2, headRefOid="b" * 40),
            verified_build(
                repository="other/repo",
                target="build/pr-2",
                requested_pr=2,
                head_sha="b" * 40,
                build={"revision": "b" * 40, "exit_code": 0},
            ),
        ],
    ) as gh:
        a = first.check()
        b = second.check()
    assert (a.number, a.head_sha) == (1, "a" * 40)
    assert (b.number, b.head_sha) == (2, "b" * 40)
    assert gh.call_args_list[0].args[4] == "owner/repo"
    assert gh.call_args_list[2].args[4] == "other/repo"
