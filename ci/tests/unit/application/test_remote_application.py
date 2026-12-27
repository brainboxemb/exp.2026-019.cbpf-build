"""
---
kind: tests
component: application
purpose: Verify remote command routing with simulated application dependencies.
tests: [ci/ci_tools/application/application.py]
context:
  architecture: ci/docs/architecture/commands.md
---
"""

# Call CIApplication directly. Substitute merge, release, storage and dispatch
# operations to verify the application's routing and error handling.

from unittest.mock import patch

import pytest

from ci.ci_tools.application import CIApplication
from ci.ci_tools.application.model import JobMode
from ci.ci_tools.commands.dispatcher import CommandHandler
from ci.ci_tools.commands.request import parse
from ci.ci_tools.reporting.recorder import RunRecorder
from ci.ci_tools.storage.hosted import StorageMode
from ci.tests.support.commands import REPO, REV, event


def test_merge_preview_does_not_dispatch(tmp_path):
    """Check merge eligibility without dispatching a verification job."""
    recorder = RunRecorder(tmp_path / "run")
    with (
        patch(
            "ci.ci_tools.application.application.merge_pr", return_value={"method": "squash"}
        ) as merge,
        patch("ci.ci_tools.application.application.JobDispatch") as dispatch,
    ):
        result = CIApplication().execute_remote(REPO, recorder, parse(f"/ci merge 1 {REV} preview"))
    merge.assert_called_once_with(REPO, 1, recorder, dry_run=True, expected_head=REV)
    dispatch.assert_not_called()
    assert result["method"] == "squash"


def test_dev_merge_does_not_dispatch(tmp_path):
    """sys01-10: Do not start a DEV verification job automatically after a merge."""
    merged = "b" * 40
    with (
        patch(
            "ci.ci_tools.application.application.merge_pr",
            return_value={"target": "dev", "merge_sha": merged},
        ),
        patch(
            "ci.ci_tools.application.application.JobDispatch", return_value={"state": "requested"}
        ) as dispatch,
    ):
        result = CIApplication().execute_remote(
            REPO, RunRecorder(tmp_path / "run"), parse(f"/ci merge 1 {REV} apply")
        )
    dispatch.assert_not_called()
    assert result["merge_sha"] == merged
    assert "verification" not in result


def test_merge_dispatch_failure_retains_merge_sha(tmp_path):
    """sys03-05: Report the actual merge SHA even when subsequent verification dispatch fails."""
    from subprocess import CalledProcessError

    with (
        patch(
            "ci.ci_tools.application.application.merge_pr",
            return_value={"target": "main", "merge_sha": REV},
        ),
        patch(
            "ci.ci_tools.application.application.JobDispatch",
            side_effect=CalledProcessError(1, "gh"),
        ),
    ):
        result = CIApplication().execute_remote(
            REPO, RunRecorder(tmp_path / "run"), parse(f"/ci merge 1 {REV} apply")
        )
    assert result["merge_sha"] == REV
    assert result["errors"]


def test_release_prepare_never_creates_draft(tmp_path):
    """Prepare a release without requesting draft creation."""
    with patch(
        "ci.ci_tools.application.application.release", return_value={"status": "prepared"}
    ) as release:
        result = CIApplication().execute_remote(
            REPO, RunRecorder(tmp_path / "run"), parse(f"/ci release prepare 42 1 {REV} v0.1.0")
        )
    assert result["status"] == "prepared"
    assert release.call_args.kwargs["draft"] is False


def test_dev_job_dispatches_exact_revision(tmp_path):
    """sys04-02: Request integrated DEV without an automatic full build."""
    with (
        patch("ci.ci_tools.application.application.gh_json", return_value={"object": {"sha": REV}}),
        patch("ci.ci_tools.application.application.JobDispatch") as dispatch,
    ):
        CIApplication().execute_remote(
            REPO, RunRecorder(tmp_path / "run"), parse(f"/ci job dev {REV}")
        )
    dispatch.assert_called_once_with(
        REPO, "dev", REV, None, mode=JobMode.STANDARD, selection=None, origin=None
    )
    dispatch.return_value.run.assert_called_once_with()


def test_build_recovery_dispatches_only_storage(tmp_path):
    """commands-04: Exact recovery does not start a build or website publication."""
    with (
        patch("ci.ci_tools.application.application.BuildStorage") as store,
        patch("ci.ci_tools.application.application.JobDispatch") as dispatch,
        patch("ci.ci_tools.application.dispatch.subprocess.run") as run,
    ):
        store.return_value.run.return_value = {"status": "success"}
        result = CIApplication().execute_remote(
            REPO, RunRecorder(tmp_path / "run"), parse("/ci build store 42 1")
        )
    assert result["status"] == "success"
    dispatch.assert_not_called()
    store.assert_called_once_with(REPO, 42, 1, tmp_path / "run/storage", mode=StorageMode.RECOVERY)
    store.return_value.run.assert_called_once_with()
    run.assert_called_once_with(["gh", "auth", "setup-git"], check=True, capture_output=True)


@pytest.mark.parametrize("command", ["/ci job dev", "/ci job main"])
def test_short_branch_job_resolves_revision(tmp_path, command):
    """sys04-02: Resolve the current branch commit for a short job command."""
    with (
        patch("ci.ci_tools.application.application.gh_json", return_value={"object": {"sha": REV}}),
        patch("ci.ci_tools.application.application.JobDispatch") as dispatch,
    ):
        CIApplication().execute_remote(REPO, RunRecorder(tmp_path / "run"), parse(command))
    dispatch.assert_called_once_with(
        REPO, command.split()[-1], REV, None, mode=JobMode.STANDARD, selection=None, origin=None
    )
    dispatch.return_value.run.assert_called_once_with()


def test_cleanup_preview_has_no_mutation(tmp_path):
    """sys03-06: Report eligible cleanup branches without deleting them."""
    from ci.ci_tools.repository.cleanup.policy import BranchDecision

    with (
        patch(
            "ci.ci_tools.repository.cleanup.operation.inspect",
            return_value=(BranchDecision("feature/a", REV, True, "merged", 1),),
        ),
        patch("ci.ci_tools.repository.cleanup.operation.delete_branch") as delete,
        patch("ci.ci_tools.repository.cleanup.operation.subprocess.run") as run,
    ):
        result = CIApplication().execute_remote(
            REPO, RunRecorder(tmp_path / "run"), parse("/ci cleanup preview")
        )
    assert result["branches"][0]["status"] == "eligible"
    delete.assert_not_called()
    run.assert_not_called()


@pytest.mark.parametrize("mode", ["preview", "apply"])
def test_targeted_cleanup_dispatch(tmp_path, mode):
    """commands-03: Dispatch a validated named ref; preview never mutates."""
    from ci.ci_tools.repository.cleanup.policy import BranchDecision

    decision = BranchDecision("feature/a", REV, True, "explicit discard")
    with (
        patch(
            "ci.ci_tools.repository.cleanup.operation.inspect", return_value=(decision,)
        ) as inspect,
        patch("ci.ci_tools.repository.cleanup.operation.delete_branch") as delete,
        patch("ci.ci_tools.repository.cleanup.operation.subprocess.run") as run,
    ):
        result = CIApplication().execute_remote(
            REPO, RunRecorder(tmp_path / "run"), parse(f"/ci cleanup branch feature/a {REV} {mode}")
        )
    inspect.assert_called_once_with(REPO, target=("feature/a", REV))
    assert result["branches"][0]["status"] == ("deleted" if mode == "apply" else "eligible")
    assert delete.call_count == run.call_count == int(mode == "apply")


def test_targeted_cleanup_refusal_is_failure(tmp_path):
    """sys03-10: A stale or unsafe target cannot trigger any deletion."""
    with (
        patch(
            "ci.ci_tools.repository.cleanup.operation.inspect", side_effect=ValueError("refused")
        ),
        patch("ci.ci_tools.repository.cleanup.operation.delete_branch") as delete,
    ):
        result = CommandHandler(
            event(f"/ci cleanup branch feature/a {REV} apply"),
            "issue_comment",
            "1",
            RunRecorder(tmp_path / "run"),
        ).run()
    assert result["status"] == "failed"
    delete.assert_not_called()


def test_post_promotion_dispatch_preserves_source(tmp_path):
    """sys05-17, commands-09: Identify a verification caused by a completed MAIN promotion."""
    command = "/ci merge 1"
    with (
        patch(
            "ci.ci_tools.application.application.merge_pr",
            return_value={"target": "main", "merge_sha": REV},
        ),
        patch("ci.ci_tools.application.application.JobDispatch") as dispatch,
    ):
        dispatch.return_value.run.return_value = {"state": "requested"}
        result = CommandHandler(
            event(command), "issue_comment", "1", RunRecorder(tmp_path / "run")
        ).run()
    assert result["status"] == "success"
    origin = dispatch.call_args.kwargs["origin"]
    assert origin["trigger"] == "promotion_verification"
    assert origin["requested_by"] == "owner"
    assert origin["command"] == command
