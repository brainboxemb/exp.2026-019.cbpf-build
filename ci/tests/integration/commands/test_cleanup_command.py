"""
---
kind: tests
component: command-integration
purpose: Preview and delete reviewed branches using real local Git refs.
tests: [ci/ci_tools/cli.py, ci/ci_tools/application/application.py, ci/ci_tools/commands/dispatcher.py]
context:
  architecture: ci/docs/architecture/execution.md
---
"""

# Run the real CLI and application with the shared mock CI environment.
# Git operations use a temporary local repository; GitHub and Woodpecker are simulated.

import pytest


def test_cleanup_command(mock_ci):
    """uc03-04: Preview and delete only a merged topic branch in a local remote.

    Scenario:
    - The local bare Git remote contains main, dev and topic at the reviewed SHA.
    - Simulate GitHub reporting topic as merged into DEV.
    - Submit cleanup preview and expect no ref changes; then submit cleanup apply.
    - Expect topic deleted through the real Git lease, main and dev unchanged,
      and the retained command report to identify the deleted branch.
    """
    repo, rev = mock_ci.repository, mock_ci.revision
    mock_ci.expect_gh(
        "api", f"repos/{repo}", response={"full_name": repo, "default_branch": "main"}
    )
    mock_ci.expect_gh(
        "api",
        f"repos/{repo}/branches?per_page=100&page=1",
        response=[
            {"name": name, "commit": {"sha": rev}, "protected": False}
            for name in ("main", "dev", "topic")
        ],
    )
    mock_ci.expect_gh(
        "api",
        f"repos/{repo}/pulls?state=all&per_page=100&page=1",
        response=[
            {
                "number": 1,
                "state": "closed",
                "merged_at": "2026-01-01T10:00:00Z",
                "head": {"ref": "topic", "sha": rev, "repo": {"full_name": repo}},
                "base": {"ref": "dev", "repo": {"full_name": repo}},
            }
        ],
    )
    before = mock_ci.refs()
    preview = mock_ci.submit("/ci cleanup preview")
    assert mock_ci.refs() == before
    assert {item["name"]: item["status"] for item in preview["result"]["branches"]}[
        "topic"
    ] == "eligible"
    mock_ci.expect_gh("auth", "setup-git")
    result = mock_ci.submit("/ci cleanup apply")
    assert mock_ci.refs().splitlines() == [f"dev {rev}", f"main {rev}"]
    assert {item["name"]: item["status"] for item in result["result"]["branches"]}[
        "topic"
    ] == "deleted"


@pytest.mark.parametrize("case", ["current", "stale", "protected"])
def test_targeted_cleanup_command(mock_ci, case):
    """commands-03, sys03-10: Apply only an explicitly reviewed topic ref.

    Scenario:
    - Supply three local refs with no merged or open PR.
    - Request preview and apply for an unmerged topic at its current or stale SHA,
      or for the protected DEV branch.
    - Only the exact current topic can be removed; preview never changes a ref.
    """
    repo, rev = mock_ci.repository, mock_ci.revision
    target = "dev" if case == "protected" else "topic"
    requested = "b" * 40 if case == "stale" else rev
    mock_ci.expect_gh(
        "api", f"repos/{repo}", response={"full_name": repo, "default_branch": "main"}
    )
    mock_ci.expect_gh(
        "api",
        f"repos/{repo}/branches?per_page=100&page=1",
        response=[
            {"name": name, "commit": {"sha": rev}, "protected": False}
            for name in ("main", "dev", "topic")
        ],
    )
    mock_ci.expect_gh("api", f"repos/{repo}/pulls?state=all&per_page=100&page=1", response=[])
    before = mock_ci.refs()
    command = f"/ci cleanup branch {target} {requested}"
    status = "success" if case == "current" else "failed"
    preview = mock_ci.submit(f"{command} preview", status=status)
    assert mock_ci.refs() == before
    if case == "current":
        assert preview["result"]["branches"][0]["status"] == "eligible"
        mock_ci.expect_gh("auth", "setup-git")
    result = mock_ci.submit(f"{command} apply", status=status)
    if case == "current":
        assert mock_ci.refs().splitlines() == [f"dev {rev}", f"main {rev}"]
        assert result["result"]["branches"][0]["status"] == "deleted"
    else:
        expected = "revision changed" if case == "stale" else "Targeted cleanup refused"
        assert expected in preview["error"] and expected in result["error"]
        assert mock_ci.refs() == before
        assert ("auth", "setup-git") not in mock_ci.gh_calls
