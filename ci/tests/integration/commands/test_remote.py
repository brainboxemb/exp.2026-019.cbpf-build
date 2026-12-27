"""
---
kind: tests
component: remote
purpose: "Exercise the actual remote request boundary without GitHub writes."
context:
  architecture: ci/docs/architecture/execution.md
---
"""

# Feed example owner commands and GitHub events to the remote request interface.
# Check accepted arguments, authorization, exact workflow inputs and reported results.
# Simulate external GitHub calls so no remote job, merge or deletion is performed.

import base64
import json
from unittest.mock import patch

import pytest

from ci.ci_tools.application import CIApplication
from ci.ci_tools.application.model import JobMode
from ci.ci_tools.commands.dispatcher import CommandHandler
from ci.ci_tools.commands.request import parse
from ci.ci_tools.reporting.recorder import RunRecorder
from ci.ci_tools.storage.hosted import StorageMode

REV = "a" * 40
REPO = "owner/repo"


def event(body, *, user_id=42, user_type="User", action="created"):
    sender = {"id": user_id, "type": user_type, "login": "owner"}
    return {
        "repository": {"full_name": REPO, "owner": {"id": 42, "type": "User"}},
        "sender": sender,
        "action": action,
        "comment": {"body": body, "user": sender},
        "issue": {"number": 1},
    }


@pytest.mark.parametrize(
    "payload,attempt",
    [
        (event("/ci cleanup apply", user_id=7), "1"),
        (event("/ci cleanup apply", user_type="Bot"), "1"),
        (event("/ci cleanup apply", action="edited"), "1"),
        (event("/ci cleanup apply"), "2"),
        (event("/ci shell ls"), "1"),
    ],
)
def test_rejected_requests_do_not_execute(tmp_path, payload, attempt):
    """Reject unauthorized or invalid command events without executing their action."""
    recorder = RunRecorder(tmp_path / "run")
    with patch("ci.ci_tools.application.CIApplication.execute_remote") as execute:
        result = CommandHandler(payload, "issue_comment", attempt, recorder).run()
    execute.assert_not_called()
    assert result["status"] == "failed"
    assert json.loads((recorder.output / "command.json").read_text()) == result


def test_manual_request(tmp_path):
    """Execute an authorized manual cleanup preview request."""
    payload = event("")
    payload["inputs"] = {"command": "/ci cleanup preview"}
    recorder = RunRecorder(tmp_path / "run")
    with patch(
        "ci.ci_tools.application.CIApplication.execute_remote", return_value={"branches": []}
    ) as execute:
        result = CommandHandler(payload, "workflow_dispatch", "1", recorder).run()
    assert result["status"] == "success"
    execute.assert_called_once_with(REPO, recorder, parse("/ci cleanup preview"), origin=None)


def test_main_job_dispatches_exact_revision(tmp_path):
    """sys01-01: Dispatch MAIN verification at the specified source revision."""
    with (
        patch("ci.ci_tools.application.application.gh_json", return_value={"object": {"sha": REV}}),
        patch("ci.ci_tools.application.dispatch.subprocess.run") as run,
    ):
        result = CIApplication().execute_remote(
            REPO, RunRecorder(tmp_path / "run"), parse(f"/ci job main {REV}")
        )
    assert result["state"] == "requested"
    assert run.call_args.args[0] == [
        "gh",
        "workflow",
        "run",
        "ci.yml",
        "--repo",
        REPO,
        "--ref",
        "main",
        "-f",
        "target=main",
        "-f",
        "expected_revision=" + REV,
    ]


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


def test_pr_job_dispatches_only_requested_revision(tmp_path):
    """sys04-02, commands-06, sys04-01: Resolve a same-repository PR and dispatch the exact requested head."""
    pr = {
        "number": 1,
        "state": "open",
        "head": {"ref": "feature/example", "sha": REV, "repo": {"full_name": REPO}},
        "base": {"ref": "dev", "repo": {"full_name": REPO}},
    }
    with (
        patch("ci.ci_tools.application.application.gh_json", return_value=pr),
        patch("ci.ci_tools.application.dispatch.subprocess.run") as run,
    ):
        result = CIApplication().execute_remote(
            REPO, RunRecorder(tmp_path / "run"), parse(f"/ci job pr 1 {REV}")
        )
    assert result["state"] == "requested"
    assert run.call_args.args[0] == [
        "gh",
        "workflow",
        "run",
        "ci.yml",
        "--repo",
        REPO,
        "--ref",
        "commands",
        "-f",
        "target=job",
        "-f",
        "expected_revision=" + REV,
        "-f",
        "source_branch=feature/example",
        "-f",
        "pr=1",
    ]


def test_stale_dev_job_never_dispatches(tmp_path):
    """sys04-03: Refuse a changed integrated revision."""
    with (
        patch(
            "ci.ci_tools.application.application.gh_json",
            return_value={"object": {"sha": "b" * 40}},
        ),
        patch("ci.ci_tools.application.dispatch.subprocess.run") as run,
        pytest.raises(ValueError, match="revision changed"),
    ):
        CIApplication().execute_remote(
            REPO, RunRecorder(tmp_path / "run"), parse(f"/ci job dev {REV}")
        )
    run.assert_not_called()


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


def test_handler_revision_in_evidence(tmp_path, monkeypatch):
    """commands-02, sys04-05: Retain the active command implementation SHA."""
    monkeypatch.setenv("COMMAND_REVISION", REV)
    recorder = RunRecorder(tmp_path / "run")
    with patch(
        "ci.ci_tools.application.CIApplication.execute_remote", return_value={"branches": []}
    ):
        result = CommandHandler(event("/ci cleanup preview"), "issue_comment", "1", recorder).run()
    assert result["handler_revision"] == REV
    assert json.loads((recorder.output / "command.json").read_text())["handler_revision"] == REV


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


@pytest.mark.parametrize(
    "command,branch,pr",
    [
        (f"/ci job pr 1 {REV} custom", "feature/example", 1),
        (f"/ci job dev {REV} custom", "dev", None),
    ],
)
def test_custom_dispatch_is_explicit(tmp_path, command, branch, pr):
    """commands-05: Custom dispatch is explicit and bound to the exact target."""
    response = (
        {"object": {"sha": REV}}
        if pr is None
        else {
            "number": pr,
            "state": "open",
            "head": {"ref": branch, "sha": REV, "repo": {"full_name": REPO}},
            "base": {"ref": "dev", "repo": {"full_name": REPO}},
        }
    )
    with (
        patch("ci.ci_tools.application.application.gh_json", return_value=response),
        patch("ci.ci_tools.application.dispatch.subprocess.run") as run,
    ):
        result = CIApplication().execute_remote(REPO, RunRecorder(tmp_path / "run"), parse(command))
    assert result["mode"] == "custom"
    assert run.call_args.args[0] == [
        "gh",
        "workflow",
        "run",
        "ci.yml",
        "--repo",
        REPO,
        "--ref",
        "commands",
        "-f",
        "target=custom",
        "-f",
        "expected_revision=" + REV,
        "-f",
        f"source_branch={branch}",
        "-f",
        f"pr={pr or ''}",
    ]


def test_pages_dispatch_is_independent(tmp_path):
    """commands-06: Dispatch exact Pages evidence without requesting a build."""
    with patch("ci.ci_tools.application.dispatch.subprocess.run") as run:
        result = CIApplication().execute_remote(
            REPO, RunRecorder(tmp_path / "run"), parse("/ci publish 42 1")
        )
    assert result == {"run_id": 42, "attempt": 1, "state": "requested"}
    assert run.call_args.args[0] == [
        "gh",
        "workflow",
        "run",
        "publication.yml",
        "--repo",
        REPO,
        "--ref",
        "main",
        "-f",
        "operation=publish",
        "-f",
        "run=42",
        "-f",
        "attempt=1",
    ]
    for command in ("/ci publish 0 1", "/ci publish 42 0", "/ci publish 42 1 extra"):
        with pytest.raises(ValueError):
            parse(command)


@pytest.mark.parametrize("target,pr", [("dev", None), ("feature/example", 1)])
def test_explicit_workflow_dispatch(tmp_path, target, pr):
    """commands-07: Forward only the explicit workflow names and test selector."""
    selection = "ci-pytest context PYTEST_SELECTION=ci/tests/integration/execution"
    command = f"/ci job dev {REV} {selection}" if pr is None else f"/ci job pr 1 {REV} {selection}"
    response = (
        {"object": {"sha": REV}}
        if pr is None
        else {
            "number": pr,
            "state": "open",
            "head": {"ref": target, "sha": REV, "repo": {"full_name": REPO}},
            "base": {"ref": "dev", "repo": {"full_name": REPO}},
        }
    )
    with (
        patch("ci.ci_tools.application.application.gh_json", return_value=response),
        patch("ci.ci_tools.application.dispatch.subprocess.run") as run,
    ):
        result = CIApplication().execute_remote(REPO, RunRecorder(tmp_path / "run"), parse(command))
    assert result["mode"] == "selection"
    assert result["selection"] == selection
    assert run.call_args.args[0] == [
        "gh",
        "workflow",
        "run",
        "ci.yml",
        "--repo",
        REPO,
        "--ref",
        "commands",
        "-f",
        "target=selection",
        "-f",
        "expected_revision=" + REV,
        "-f",
        f"source_branch={target}",
        "-f",
        f"pr={pr or ''}",
        "-f",
        "selection=" + selection,
    ]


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


@pytest.mark.parametrize("check", [False, True])
@pytest.mark.parametrize("verified", [False, True])
def test_short_merge_requires_current_verified_head(tmp_path, check, verified):
    """sys03-02, merge-01: Remote requests exercise the shared merge eligibility operation."""
    pr = {
        "number": 1,
        "state": "OPEN",
        "headRefOid": REV,
        "headRefName": "feature/example",
        "baseRefName": "dev",
        "isCrossRepository": False,
        "isDraft": False,
        "mergeable": "MERGEABLE",
        "statusCheckRollup": [],
    }
    record = {
        "repository": REPO,
        "target": "build/pr-1",
        "requested_pr": 1,
        "head_sha": REV if verified else "b" * 40,
        "conclusion": "success",
        "build_evidence": "verified",
        "output_evidence": "verified",
        "build": {"revision": REV, "exit_code": 0},
    }
    response = {"content": base64.b64encode(json.dumps(record).encode()).decode()}
    recorder = RunRecorder(tmp_path / "run")
    command = "/ci merge 1 check" if check else "/ci merge 1"
    with patch(
        "ci.ci_tools.repository.merge.operation.gh_json",
        side_effect=[pr, response, {"merged": True, "sha": "b" * 40}],
    ) as gh:
        if verified:
            result = CIApplication().execute_remote(REPO, recorder, parse(command))
            assert result["head_sha"] == REV
            assert ("merge_sha" in result) is not check
        else:
            with pytest.raises(ValueError, match="no successful verified build"):
                CIApplication().execute_remote(REPO, recorder, parse(command))
    writes = [call for call in gh.call_args_list if "PUT" in call.args]
    assert len(writes) == int(verified and not check)
    if writes:
        assert f"sha={REV}" in writes[0].args


def test_authenticated_comment_forwards_original_origin(tmp_path):
    """sys05-16, sys05-18, commands-09: Pass the verified owner, app, comment and reason as data."""
    command = '/ci job dev ci-pytest context --reason "Verify | $(not shell)"'
    payload = event(command)
    payload["comment"].update(
        html_url=f"https://github.com/{REPO}/issues/1#issuecomment-42",
        performed_via_github_app={"name": "ChatGPT Codex Connector"},
    )
    with (
        patch("ci.ci_tools.application.application.gh_json", return_value={"object": {"sha": REV}}),
        patch("ci.ci_tools.application.dispatch.subprocess.run") as run,
    ):
        result = CommandHandler(payload, "issue_comment", "1", RunRecorder(tmp_path / "run")).run()
    assert result["status"] == "success"
    assert result["result"]["origin_forwarded"] is True
    args = run.call_args.args[0]
    assert args[args.index("selection=ci-pytest context") + 1] == "-f"
    origin = json.loads(args[-1].removeprefix("build_origin="))
    assert origin == result["build_origin"]
    assert origin == {
        "trigger": "issue_comment",
        "requested_by": "owner",
        "application": "ChatGPT Codex Connector",
        "command": command,
        "reason": "Verify | $(not shell)",
        "source": f"https://github.com/{REPO}/issues/1#issuecomment-42",
    }


@pytest.mark.parametrize("supported", [True, False])
def test_main_origin_respects_independent_controller(tmp_path, supported):
    """commands-09: Forward origin only when the independently promoted MAIN supports it."""
    content = "\n      build_origin:\n" if supported else "\n      target:\n"
    command = '/ci job main --reason "Verify MAIN"'
    with (
        patch(
            "ci.ci_tools.application.application.gh_json",
            return_value={"object": {"sha": REV}},
        ),
        patch(
            "ci.ci_tools.application.dispatch.gh_json",
            return_value={"content": base64.b64encode(content.encode()).decode()},
        ),
        patch("ci.ci_tools.application.dispatch.subprocess.run") as run,
    ):
        result = CommandHandler(
            event(command), "issue_comment", "1", RunRecorder(tmp_path / "run")
        ).run()
    assert result["status"] == "success"
    assert result["result"]["origin_forwarded"] is supported
    assert any(arg.startswith("build_origin=") for arg in run.call_args.args[0]) is supported
    assert result["build_origin"]["reason"] == "Verify MAIN"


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


def test_command_handlers_keep_reports_separate(tmp_path):
    """commands-02: An unauthorized event cannot reuse another handler's authorization."""
    allowed = CommandHandler(
        event("/ci cleanup preview"), "issue_comment", "1", RunRecorder(tmp_path / "allowed")
    )
    refused = CommandHandler(
        event("/ci cleanup apply", user_id=7),
        "issue_comment",
        "1",
        RunRecorder(tmp_path / "refused"),
    )
    with patch(
        "ci.ci_tools.application.CIApplication.execute_remote",
        autospec=True,
        return_value={"branches": []},
    ) as execute:
        first = allowed.run()
        second = refused.run()
    assert first["status"] == "success"
    assert second["status"] == "failed"
    assert "request" not in second
    application = execute.call_args.args[0]
    assert isinstance(application, CIApplication)
    execute.assert_called_once_with(
        application, REPO, allowed.recorder, parse("/ci cleanup preview"), origin=None
    )
    assert json.loads((allowed.recorder.output / "command.json").read_text())["status"] == "success"
    assert json.loads((refused.recorder.output / "command.json").read_text()) == second
