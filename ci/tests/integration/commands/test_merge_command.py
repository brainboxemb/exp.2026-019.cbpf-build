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
