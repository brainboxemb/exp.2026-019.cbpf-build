"""
---
kind: tests
component: cleanup
purpose: Verify actual cleanup and refusal paths against a local Git remote.
tests:
  - ci/ci_tools/repository/cleanup/operation.py
  - ci/ci_tools/repository/cleanup/policy.py
context:
  architecture: ci/docs/architecture/execution.md
  requirements: ci/docs/design/cleanup.yml
---
"""

# Simulate GitHub branch and PR inventories, and run cleanup against local Git refs.
# Check eligibility, preview, exact-SHA deletion, refusal of protected or changed
# branches, and the saved outcome of each operation. No remote GitHub ref is modified.

import json
import subprocess

import pytest

from ci.ci_tools.cli import main
from ci.ci_tools.reporting.recorder import RunRecorder
from ci.ci_tools.repository.cleanup.operation import (
    CleanupOperation,
    cleanup,
    delete_branch,
)
from ci.ci_tools.repository.cleanup.policy import BranchDecision
from ci.tests.support.repository import branch, pull


def test_git_lease_protects_advanced_branch(mock_ci):
    """cleanup-04: A real Git lease prevents deletion of a changed head."""
    first = mock_ci.revision
    second = mock_ci.advance_branch("topic")
    remote = str(mock_ci.remote)
    with pytest.raises(subprocess.CalledProcessError):
        delete_branch(remote, BranchDecision("topic", first, True, "merged", 1))
    assert mock_ci.git(mock_ci.remote, "rev-parse", "refs/heads/topic") == second
    delete_branch(remote, BranchDecision("topic", second, True, "merged", 2))
    assert all(not line.startswith("topic ") for line in mock_ci.refs().splitlines())


@pytest.mark.parametrize("apply", [False, True])
def test_local_targeted_cleanup(mock_ci, capsys, apply):
    """sys03-07: The local CLI previews or applies only the explicitly selected ref."""
    repo, rev = mock_ci.repository, mock_ci.revision
    mock_ci.expect_gh(
        "api", f"repos/{repo}", response={"full_name": repo, "default_branch": "main"}
    )
    mock_ci.expect_gh(
        "api",
        f"repos/{repo}/branches?per_page=100&page=1",
        response=[branch(name, rev) for name in ("main", "dev", "topic")],
    )
    mock_ci.expect_gh("api", f"repos/{repo}/pulls?state=all&per_page=100&page=1", response=[])
    argv = ["cleanup", "--repo", repo, "--branch", "topic", rev]
    before = mock_ci.refs()
    assert main(argv + (["--apply"] if apply else [])) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["branches"][0]["status"] == ("deleted" if apply else "eligible")
    expected = [f"dev {rev}", f"main {rev}"] if apply else before.splitlines()
    assert mock_ci.refs().splitlines() == expected


def test_cleanup_reports_actual_deletion_outcomes(mock_ci):
    """cleanup-04, sys03-08: Report a real stale lease and continue other deletions."""
    repo, rev = mock_ci.repository, mock_ci.revision
    remote, work = mock_ci.remote, mock_ci.checkout
    for name in ("failed", "removed", "kept"):
        mock_ci.git(work, "push", str(remote), f"HEAD:refs/heads/{name}")
    mock_ci.expect_gh(
        "api", f"repos/{repo}", response={"full_name": repo, "default_branch": "main"}
    )
    mock_ci.expect_gh(
        "api",
        f"repos/{repo}/branches?per_page=100&page=1",
        response=[
            branch(name, rev, protected=name == "kept")
            for name in ("dev", "failed", "kept", "main", "removed", "topic")
        ],
    )

    def pulls():
        # Advance failed after the branch inventory was read but before deletion.
        mock_ci.advance_branch("failed")
        return [pull("failed", rev), pull("removed", rev)]

    mock_ci.expect_gh("api", f"repos/{repo}/pulls?state=all&per_page=100&page=1", response=pulls)
    result = cleanup(repo, RunRecorder(mock_ci.root / "run"), apply=True)
    assert {item["name"]: item["status"] for item in result["branches"]} == {
        "dev": "kept",
        "failed": "failed",
        "kept": "kept",
        "main": "kept",
        "removed": "deleted",
        "topic": "kept",
    }
    assert len(result["errors"]) == 1
    assert result["errors"][0].startswith("failed: ")
    assert mock_ci.git(remote, "rev-parse", "refs/heads/failed") != rev
    assert mock_ci.git(remote, "rev-parse", "refs/heads/kept") == rev
    assert not any(line.startswith("removed ") for line in mock_ci.refs().splitlines())


def test_cleanup_use_case(mock_ci, capsys):
    """uc03-04, cleanup-04: Preview and apply actual eligible Git ref changes.

    Scenario:
    - Create local branches for merged, unmerged, open-PR and protected work.
    - Run local cleanup preview and apply, using simulated GitHub inventories.
    - Only the merged branch is removed. Protected branches are refused even
      when targeted explicitly. The exact unmerged topic may be discarded.
    - Check the actual remote refs and the saved cleanup report for each command.
    """
    repo, sha = mock_ci.repository, mock_ci.revision
    work, remote = mock_ci.checkout, mock_ci.remote
    initial = {"main", "dev", "merged", "unmerged", "active", "protected"}
    mock_ci.git(work, "push", str(remote), ":refs/heads/topic")
    mock_ci.git(work, "push", str(remote), *(f"HEAD:refs/heads/{name}" for name in sorted(initial)))
    pulls = [pull("merged", sha), pull("active", sha, state="open", merged=False)]

    def refs():
        return {line.split()[0] for line in mock_ci.refs().splitlines()}

    mock_ci.expect_gh(
        "api", f"repos/{repo}", response={"full_name": repo, "default_branch": "main"}
    )
    mock_ci.expect_gh(
        "api",
        f"repos/{repo}/branches?per_page=100&page=1",
        response=lambda: [
            branch(name, sha, protected=name == "protected") for name in sorted(refs())
        ],
    )
    mock_ci.expect_gh("api", f"repos/{repo}/pulls?state=all&per_page=100&page=1", response=pulls)

    def invoke(*args, expected=0):
        before = set(work.glob("build/commands/*/cleanup.json"))
        code = main(["cleanup", "--repo", repo, *args])
        report = json.loads(capsys.readouterr().out)
        assert code == expected, report
        (saved,) = set(work.glob("build/commands/*/cleanup.json")) - before
        assert json.loads(saved.read_text()) == report
        return report

    preview = invoke()
    assert refs() == initial
    eligible = {row["name"] for row in preview["branches"] if row["status"] == "eligible"}
    assert eligible == {"merged"}
    applied = invoke("--apply")
    assert refs() == initial - {"merged"}
    deleted = {row["name"] for row in applied["branches"] if row["status"] == "deleted"}
    assert deleted == {"merged"}
    assert not applied["errors"]

    for name in ("main", "dev", "active", "protected"):
        refused = invoke("--apply", "--branch", name, sha, expected=1)
        assert "Targeted cleanup refused" in refused["errors"][0]
        assert refs() == initial - {"merged"}

    targeted = invoke("--apply", "--branch", "unmerged", sha)
    assert targeted["branches"][0]["status"] == "deleted"
    assert targeted["branches"][0]["reason"] == "explicit discard; no exact merged DEV PR"
    assert refs() == initial - {"merged", "unmerged"}


def test_cleanup_operation_checks_again_after_preview(mock_ci):
    """cleanup-03, cleanup-04: Apply cannot reuse a preview of a now-changed branch."""
    repo, rev = mock_ci.repository, mock_ci.revision
    operation = CleanupOperation(repo, RunRecorder(mock_ci.root / "run"), target=("topic", rev))
    mock_ci.expect_gh(
        "api", f"repos/{repo}", response={"full_name": repo, "default_branch": "main"}
    )
    mock_ci.expect_gh(
        "api",
        f"repos/{repo}/branches?per_page=100&page=1",
        response=lambda: [branch(*line.split()) for line in mock_ci.refs().splitlines()],
    )
    mock_ci.expect_gh("api", f"repos/{repo}/pulls?state=all&per_page=100&page=1", response=[])
    preview = operation.run(apply=False)
    assert preview["branches"][0]["status"] == "eligible"
    new = mock_ci.advance_branch("topic")
    before = mock_ci.refs()
    with pytest.raises(ValueError, match="revision changed"):
        operation.run(apply=True)
    assert new != rev
    assert mock_ci.refs() == before
