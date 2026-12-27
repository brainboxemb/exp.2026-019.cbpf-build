"""
---
kind: tests
component: merge
purpose: Verify local CLI refusal when current PR build evidence is absent.
tests: [ci/ci_tools/cli.py, ci/ci_tools/repository/merge/operation.py]
context:
  architecture: ci/docs/architecture/execution.md
---
"""

# Run the real CLI and application with the shared mock GitHub boundary.
# A missing retained build record must not cause a merge request.

import subprocess

import pytest

from ci.ci_tools.cli import main


@pytest.mark.parametrize("dry_run", [True, False])
def test_local_cli_refuses_missing_dev_evidence(mock_ci, dry_run):
    """merge-01, sys03-02: The local entry point cannot bypass candidate verification."""
    repo, rev = mock_ci.repository, mock_ci.revision
    mock_ci.expect_gh(
        "pr",
        "view",
        "1",
        "--repo",
        repo,
        "--json",
        "number,headRefName,baseRefName,headRefOid,isCrossRepository,state,isDraft,mergeable,statusCheckRollup",
        response={
            "number": 1,
            "headRefName": "topic",
            "baseRefName": "dev",
            "headRefOid": rev,
            "isCrossRepository": False,
            "state": "OPEN",
            "isDraft": False,
            "mergeable": "MERGEABLE",
            "statusCheckRollup": [],
        },
    )

    def missing_record():
        raise subprocess.CalledProcessError(1, ["gh", "api"], stderr="Not Found")

    mock_ci.expect_gh(
        "api",
        f"repos/{repo}/contents/record.json?ref=build%2Fpr-1",
        response=missing_record,
    )
    before = mock_ci.refs()
    args = ["merge", "1", "--repo", repo]
    if dry_run:
        args.append("--dry-run")
    assert main(args) == 1
    assert not any("PUT" in call for call in mock_ci.gh_calls)
    assert mock_ci.refs() == before
