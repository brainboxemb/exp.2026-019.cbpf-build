"""
---
kind: tests
component: remote
purpose: Verify direct application dispatch and authenticated request handling at the external CLI boundary.
tests: [ci/ci_tools/application/application.py, ci/ci_tools/application/dispatch.py, ci/ci_tools/commands/dispatcher.py]
context:
  architecture: ci/docs/architecture/execution.md
---
"""

# Run the real application and dispatch components. MockCI simulates only
# external GitHub calls; local Git commits and command reports are real.

import base64
import json

import pytest

from ci.ci_tools.application import CIApplication
from ci.ci_tools.commands.request import parse
from ci.ci_tools.reporting.recorder import RunRecorder


def execute(mock_ci, command):
    """Call the application directly, without adding owner-comment metadata."""
    return CIApplication().execute_remote(
        mock_ci.repository, RunRecorder(mock_ci.root / "run"), parse(command)
    )


def current_ref(mock_ci, branch):
    """Register the current SHA of a real local remote branch."""
    rev = mock_ci.git(mock_ci.remote, "rev-parse", f"refs/heads/{branch}")
    mock_ci.expect_gh(
        "api",
        f"repos/{mock_ci.repository}/git/ref/heads/{branch}",
        response={"object": {"sha": rev}},
    )
    return rev


def open_pr(mock_ci, branch="feature/example"):
    """Register an open PR whose head refers to a real local commit."""
    repo = mock_ci.repository
    rev = mock_ci.revision
    mock_ci.git(mock_ci.checkout, "push", str(mock_ci.remote), f"{rev}:refs/heads/{branch}")
    rev = mock_ci.advance_branch(branch)
    mock_ci.git(mock_ci.checkout, "switch", "dev")
    mock_ci.expect_gh(
        "api",
        f"repos/{repo}/pulls/1",
        response={
            "number": 1,
            "state": "open",
            "head": {"ref": branch, "sha": rev, "repo": {"full_name": repo}},
            "base": {"ref": "dev", "repo": {"full_name": repo}},
        },
    )
    return rev


def dispatches(mock_ci):
    """Return all external workflow requests, in the order received."""
    return [call for call in mock_ci.gh_calls if call[:2] == ("workflow", "run")]


def test_main_job_dispatches_exact_revision(mock_ci):
    """sys01-01: Dispatch MAIN verification at the specified source revision."""
    rev = current_ref(mock_ci, "main")
    expected = mock_ci.expect_dispatch(
        "ci.yml", "main", {"target": "main", "expected_revision": rev}
    )
    result = execute(mock_ci, f"/ci job main {rev}")
    assert result["state"] == "requested"
    assert dispatches(mock_ci) == [expected]


def test_pr_job_dispatches_only_requested_revision(mock_ci):
    """sys04-02, commands-06, sys04-01: Resolve a same-repository PR and dispatch the exact requested head."""
    rev = open_pr(mock_ci)
    expected = mock_ci.expect_dispatch(
        "ci.yml",
        "commands",
        {
            "target": "job",
            "expected_revision": rev,
            "source_branch": "feature/example",
            "pr": "1",
        },
    )
    result = execute(mock_ci, f"/ci job pr 1 {rev}")
    assert result["state"] == "requested"
    assert dispatches(mock_ci) == [expected]


def test_stale_dev_job_never_dispatches(mock_ci):
    """sys04-03: Refuse a changed integrated revision."""
    old = mock_ci.revision
    assert mock_ci.advance_branch("dev") != old
    current_ref(mock_ci, "dev")
    with pytest.raises(ValueError, match="revision changed"):
        execute(mock_ci, f"/ci job dev {old}")
    assert not dispatches(mock_ci)


@pytest.mark.parametrize(
    "command,branch,pr",
    [
        ("/ci job pr 1 aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa custom", "feature/example", 1),
        ("/ci job dev aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa custom", "dev", None),
    ],
)
def test_custom_dispatch_is_explicit(mock_ci, command, branch, pr):
    """commands-05: Custom dispatch is explicit and bound to the exact target."""
    rev = open_pr(mock_ci, branch) if pr else current_ref(mock_ci, branch)
    expected = mock_ci.expect_dispatch(
        "ci.yml",
        "commands",
        {
            "target": "custom",
            "expected_revision": rev,
            "source_branch": branch,
            "pr": str(pr or ""),
        },
    )
    result = execute(mock_ci, command.replace("a" * 40, rev))
    assert result["mode"] == "custom"
    assert dispatches(mock_ci) == [expected]


def test_pages_dispatch_is_independent(mock_ci):
    """commands-06: Dispatch exact Pages evidence without requesting a build."""
    expected = mock_ci.expect_dispatch(
        "publication.yml", "main", {"operation": "publish", "run": "42", "attempt": "1"}
    )
    result = execute(mock_ci, "/ci publish 42 1")
    assert result == {"run_id": 42, "attempt": 1, "state": "requested"}
    assert dispatches(mock_ci) == [expected]
    for command in ("/ci publish 0 1", "/ci publish 42 0", "/ci publish 42 1 extra"):
        with pytest.raises(ValueError):
            parse(command)


@pytest.mark.parametrize("target,pr", [("dev", None), ("feature/example", 1)])
def test_explicit_workflow_dispatch(mock_ci, target, pr):
    """commands-07: Forward only the explicit workflow names and test selector."""
    rev = open_pr(mock_ci, target) if pr else current_ref(mock_ci, target)
    selection = "ci-pytest context PYTEST_SELECTION=ci/tests/integration/execution"
    command = f"/ci job pr 1 {rev} {selection}" if pr else f"/ci job dev {rev} {selection}"
    expected = mock_ci.expect_dispatch(
        "ci.yml",
        "commands",
        {
            "target": "selection",
            "expected_revision": rev,
            "source_branch": target,
            "pr": str(pr or ""),
            "selection": selection,
        },
    )
    result = execute(mock_ci, command)
    assert result["mode"] == "selection"
    assert result["selection"] == selection
    assert dispatches(mock_ci) == [expected]


@pytest.mark.parametrize("check", [False, True])
@pytest.mark.parametrize("verified", [False, True])
def test_short_merge_requires_current_verified_head(mock_ci, check, verified):
    """sys03-02, merge-01: Remote requests exercise the shared merge eligibility operation."""
    repo, base = mock_ci.repository, mock_ci.revision
    rev = open_pr(mock_ci)
    before = mock_ci.refs()
    pr = {
        "number": 1,
        "state": "OPEN",
        "headRefOid": rev,
        "headRefName": "feature/example",
        "baseRefName": "dev",
        "isCrossRepository": False,
        "isDraft": False,
        "mergeable": "MERGEABLE",
        "statusCheckRollup": [],
    }
    mock_ci.expect_gh(
        "pr",
        "view",
        "1",
        "--repo",
        repo,
        "--json",
        "number,headRefName,baseRefName,headRefOid,isCrossRepository,state,isDraft,mergeable,statusCheckRollup",
        response=pr,
    )
    record = {
        "repository": repo,
        "target": "build/pr-1",
        "requested_pr": 1,
        "head_sha": rev if verified else base,
        "conclusion": "success",
        "build_evidence": "verified",
        "output_evidence": "verified",
        "build": {"revision": rev, "exit_code": 0},
    }
    mock_ci.expect_gh(
        "api",
        f"repos/{repo}/contents/record.json?ref=build%2Fpr-1",
        response={"content": base64.b64encode(json.dumps(record).encode()).decode()},
    )

    def merge():
        work = mock_ci.checkout
        mock_ci.git(work, "merge", "--squash", rev)
        mock_ci.git(work, "commit", "-m", "Squash PR 1")
        merged = mock_ci.git(work, "rev-parse", "HEAD")
        mock_ci.git(work, "push", str(mock_ci.remote), "HEAD:refs/heads/dev")
        return {"merged": True, "sha": merged}

    if verified and not check:
        mock_ci.expect_gh(
            "api",
            "--method",
            "PUT",
            f"repos/{repo}/pulls/1/merge",
            "-f",
            f"sha={rev}",
            "-f",
            "merge_method=squash",
            response=merge,
        )
    command = "/ci merge 1 check" if check else "/ci merge 1"
    if verified:
        result = execute(mock_ci, command)
        assert result["head_sha"] == rev
        assert ("merge_sha" in result) is not check
    else:
        with pytest.raises(ValueError, match="no successful verified build"):
            execute(mock_ci, command)
    writes = [call for call in mock_ci.gh_calls if "PUT" in call]
    assert len(writes) == int(verified and not check)
    if writes:
        assert f"sha={rev}" in writes[0]
        merged = mock_ci.git(mock_ci.remote, "rev-parse", "refs/heads/dev")
        assert result["merge_sha"] == merged
        assert mock_ci.git(mock_ci.remote, "rev-parse", f"{merged}^") == base
        assert mock_ci.git(mock_ci.remote, "rev-parse", f"{merged}^{{tree}}") == mock_ci.git(
            mock_ci.remote, "rev-parse", f"{rev}^{{tree}}"
        )
    else:
        assert mock_ci.refs() == before


def test_authenticated_comment_forwards_original_origin(mock_ci):
    """sys05-16, sys05-18, commands-09: Pass the verified owner, app, comment and reason as data."""
    command = '/ci job dev ci-pytest context --reason "Verify | $(not shell)"'
    rev = current_ref(mock_ci, "dev")
    origin = mock_ci.origin(
        command, reason="Verify | $(not shell)", application="ChatGPT Codex Connector"
    )
    expected = mock_ci.expect_dispatch(
        "ci.yml",
        "commands",
        {
            "target": "selection",
            "expected_revision": rev,
            "source_branch": "dev",
            "pr": "",
            "selection": "ci-pytest context",
            "build_origin": json.dumps(origin, separators=(",", ":")),
        },
    )
    result = mock_ci.submit(command, application="ChatGPT Codex Connector")
    assert result["status"] == "success"
    assert result["result"]["origin_forwarded"] is True
    assert dispatches(mock_ci) == [expected]
    args = expected
    assert args[args.index("selection=ci-pytest context") + 1] == "-f"
    assert json.loads(args[-1].removeprefix("build_origin=")) == result["build_origin"] == origin


@pytest.mark.parametrize("supported", [True, False])
def test_main_origin_respects_independent_controller(mock_ci, supported):
    """commands-09: Forward origin only when the independently promoted MAIN supports it."""
    content = "\n      build_origin:\n" if supported else "\n      target:\n"
    command = '/ci job main --reason "Verify MAIN"'
    rev = current_ref(mock_ci, "main")
    mock_ci.expect_gh(
        "api",
        f"repos/{mock_ci.repository}/contents/.github/workflows/ci.yml?ref={rev}",
        response={"content": base64.b64encode(content.encode()).decode()},
    )
    inputs = {"target": "main", "expected_revision": rev}
    if supported:
        inputs["build_origin"] = json.dumps(
            mock_ci.origin(command, reason="Verify MAIN"), separators=(",", ":")
        )
    expected = mock_ci.expect_dispatch("ci.yml", "main", inputs)
    result = mock_ci.submit(command)
    assert result["status"] == "success"
    assert result["result"]["origin_forwarded"] is supported
    assert dispatches(mock_ci) == [expected]
    assert any(arg.startswith("build_origin=") for arg in expected) is supported
    assert result["build_origin"]["reason"] == "Verify MAIN"
