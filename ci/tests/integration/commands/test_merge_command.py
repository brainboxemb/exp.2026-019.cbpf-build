"""
---
kind: tests
component: command-integration
purpose: Check and apply PR merges against a local Git repository.
tests: [ci/ci_tools/cli.py, ci/ci_tools/application/application.py, ci/ci_tools/commands/dispatcher.py]
context:
  architecture: ci/docs/architecture/execution.md
---
"""

# Run the real CLI and application with the shared mock CI environment.
# Git operations use a temporary local repository; GitHub and Woodpecker are simulated.

import base64
import json
import subprocess

import pytest


@pytest.mark.parametrize("stale", [False, True])
def test_merge_command(mock_ci, stale):
    """uc03-02, sys01-10, sys03-01, sys03-05, merge-01: Check and merge a verified PR.

    Scenario:
    - Create a topic commit adding a file not present on DEV or MAIN.
    - Supply open PR 1 to DEV and retained successful evidence for the topic SHA
      or the earlier DEV SHA.
    - Submit /ci merge 1 check, then /ci merge 1. Simulate GitHub applying the
      guarded squash request to the local Git remote.
    - Verify the actual DEV commit and file, or unchanged refs on stale evidence.
      Neither command starts a subsequent DEV job.
    """
    repo, base = mock_ci.repository, mock_ci.revision
    checkout = mock_ci.checkout
    mock_ci.git(checkout, "switch", "-c", "topic")
    mock_ci.write("feature.txt", "Merged feature\n")
    mock_ci.git(checkout, "add", "feature.txt")
    mock_ci.git(checkout, "commit", "-m", "Topic change")
    rev = mock_ci.git(checkout, "rev-parse", "HEAD")
    mock_ci.git(checkout, "push", str(mock_ci.remote), "HEAD:refs/heads/topic")
    mock_ci.git(checkout, "switch", "dev")
    before = mock_ci.refs()
    pr = {
        "number": 1,
        "state": "OPEN",
        "headRefOid": rev,
        "headRefName": "topic",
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
        "head_sha": base if stale else rev,
        "conclusion": "success",
        "build_evidence": "verified",
        "output_evidence": "verified",
        "build": {"revision": base if stale else rev, "exit_code": 0},
    }
    mock_ci.expect_gh(
        "api",
        f"repos/{repo}/contents/record.json?ref=build%2Fpr-1",
        response={"content": base64.b64encode(json.dumps(record).encode()).decode()},
    )
    status = "failed" if stale else "success"
    checked = mock_ci.submit("/ci merge 1 check", status=status)
    assert mock_ci.refs() == before
    if not stale:
        assert checked["result"] == {
            "number": 1,
            "method": "squash",
            "head_sha": rev,
            "target": "dev",
        }

        def squash_merge():
            # Simulate the GitHub merge API using the local DEV and topic commits.
            mock_ci.git(checkout, "merge", "--squash", "topic")
            mock_ci.git(checkout, "commit", "-m", "Squash PR 1")
            merged = mock_ci.git(checkout, "rev-parse", "HEAD")
            mock_ci.git(checkout, "push", str(mock_ci.remote), "HEAD:refs/heads/dev")
            return {"merged": True, "sha": merged}

        mock_ci.expect_gh(
            "api",
            "--method",
            "PUT",
            f"repos/{repo}/pulls/1/merge",
            "-f",
            f"sha={rev}",
            "-f",
            "merge_method=squash",
            response=squash_merge,
        )
    applied = mock_ci.submit("/ci merge 1", status=status)
    writes = [call for call in mock_ci.gh_calls if "PUT" in call]
    assert len(writes) == int(not stale)
    if stale:
        assert "no successful verified build" in checked["error"]
        assert "no successful verified build" in applied["error"]
        assert mock_ci.refs() == before
    else:
        merged = mock_ci.git(mock_ci.remote, "rev-parse", "refs/heads/dev")
        assert applied["result"]["merge_sha"] == merged
        assert mock_ci.git(mock_ci.remote, "show", "dev:feature.txt") == "Merged feature"
        assert mock_ci.git(mock_ci.remote, "rev-list", "--parents", "-n", "1", merged) == (
            f"{merged} {base}"
        )
        assert mock_ci.refs().splitlines() == [f"dev {merged}", f"main {base}", f"topic {rev}"]
    assert not any(call[:2] == ("workflow", "run") for call in mock_ci.gh_calls)
    assert not mock_ci.native_calls



@pytest.mark.parametrize("outcome", ["success", "failed-check", "dispatch-failed"])
def test_main_promotion_command(mock_ci, outcome):
    """uc03-05, sys03-03, sys03-05, sys05-17: Promote DEV only after a passed check.

    Scenario:
    - Create a new DEV commit that is not on MAIN.
    - Simulate the GitHub candidate check and submit merge check and apply.
    - A successful check permits a two-parent merge and dispatches MAIN
      verification at the resulting SHA. A failed check leaves all refs alone.
    - If dispatch fails after merge, the report still identifies the actual merge.
    """
    repo, base = mock_ci.repository, mock_ci.revision
    checkout, remote = mock_ci.checkout, mock_ci.remote
    dev = mock_ci.advance_branch("dev")
    mock_ci.git(checkout, "switch", "dev")
    before = mock_ci.refs()
    pr = {
        "number": 2,
        "state": "OPEN",
        "headRefOid": dev,
        "headRefName": "dev",
        "baseRefName": "main",
        "isCrossRepository": False,
        "isDraft": False,
        "mergeable": "MERGEABLE",
        "statusCheckRollup": [
            {
                "name": "Build and test",
                "workflowName": "CI",
                "status": "COMPLETED",
                "conclusion": "FAILURE" if outcome == "failed-check" else "SUCCESS",
            }
        ],
    }
    mock_ci.expect_gh(
        "pr",
        "view",
        "2",
        "--repo",
        repo,
        "--json",
        "number,headRefName,baseRefName,headRefOid,isCrossRepository,state,isDraft,mergeable,statusCheckRollup",
        response=pr,
    )
    status = "failed" if outcome == "failed-check" else "success"
    checked = mock_ci.submit("/ci merge 2 check", status=status)
    assert mock_ci.refs() == before
    assert not any(call[:2] == ("workflow", "run") for call in mock_ci.gh_calls)
    command = f"/ci merge 2 {dev} apply"
    if outcome == "failed-check":
        applied = mock_ci.submit(command, status="failed")
        assert "must be successful" in checked["error"]
        assert "must be successful" in applied["error"]
        assert mock_ci.refs() == before
        assert not any("PUT" in call for call in mock_ci.gh_calls)
        assert not mock_ci.native_calls
        return

    assert checked["result"]["method"] == "merge"
    assert checked["result"]["head_sha"] == dev

    def fail_dispatch():
        raise subprocess.CalledProcessError(1, ["gh", "workflow", "run", "ci.yml"])

    def merge_main():
        # Simulate GitHub's merge API with a real local two-parent Git commit.
        mock_ci.git(checkout, "switch", "-c", "main", base)
        mock_ci.git(checkout, "merge", "--no-ff", dev, "-m", "Promote DEV")
        merged = mock_ci.git(checkout, "rev-parse", "HEAD")
        mock_ci.git(checkout, "push", str(remote), "HEAD:refs/heads/main")
        mock_ci.expect_gh(
            "api",
            f"repos/{repo}/contents/.github/workflows/ci.yml?ref={merged}",
            response={"content": base64.b64encode(b"\n      build_origin:\n").decode()},
        )
        origin = {**mock_ci.origin(command), "trigger": "promotion_verification"}
        dispatch = mock_ci.expect_dispatch(
            "ci.yml",
            "main",
            {
                "target": "main",
                "expected_revision": merged,
                "build_origin": json.dumps(origin, separators=(",", ":")),
            },
        )
        if outcome == "dispatch-failed":
            mock_ci.expect_gh(*dispatch, response=fail_dispatch)
        return {"merged": True, "sha": merged}

    mock_ci.expect_gh(
        "api",
        "--method",
        "PUT",
        f"repos/{repo}/pulls/2/merge",
        "-f",
        f"sha={dev}",
        "-f",
        "merge_method=merge",
        response=merge_main,
    )
    status = "failed" if outcome == "dispatch-failed" else "success"
    applied = mock_ci.submit(command, status=status)["result"]
    merged = mock_ci.git(remote, "rev-parse", "refs/heads/main")
    assert applied["merge_sha"] == merged
    assert mock_ci.git(remote, "rev-list", "--parents", "-n", "1", merged) == (
        f"{merged} {base} {dev}"
    )
    assert mock_ci.refs().splitlines() == [f"dev {dev}", f"main {merged}", f"topic {base}"]
    assert mock_ci.git(remote, "show", "main:source-revision.txt") == mock_ci.git(
        remote, "show", "dev:source-revision.txt"
    )
    dispatches = [call for call in mock_ci.gh_calls if call[:2] == ("workflow", "run")]
    assert len(dispatches) == 1
    if outcome == "dispatch-failed":
        assert "Merge succeeded; CI dispatch failed" in applied["errors"][0]
        assert "verification" not in applied
        assert not mock_ci.native_calls
    else:
        assert applied["verification"]["revision"] == merged
        output = mock_ci.build_dispatched(dispatches[0])
        job = json.loads((output / "job.json").read_text())
        assert job["revision"] == merged and job["passed"] is True
        assert job["build_trigger"]["trigger"] == "promotion_verification"
        assert job["build_trigger"]["command"] == command
