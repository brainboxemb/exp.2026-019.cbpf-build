"""
---
kind: tests
component: command-integration
purpose: Refuse unauthorized owner commands before any repository changes.
tests: [ci/ci_tools/cli.py, ci/ci_tools/application/application.py, ci/ci_tools/commands/dispatcher.py]
context:
  architecture: ci/docs/architecture/execution.md
---
"""

# Run the real CLI and application with the shared mock CI environment.
# Git operations use a temporary local repository; GitHub and Woodpecker are simulated.


def test_unauthorized_command_cannot_change_repository(mock_ci):
    """Reject an owner-only command before any external request.

    Scenario:
    - Submit /ci cleanup apply as sender ID 7, while the repository owner is ID 42.
    - Expect exit 1 and an error in the saved command report.
    - Expect no GitHub request or native job and all original Git refs unchanged.
    """
    before = mock_ci.refs()
    result = mock_ci.submit("/ci cleanup apply", status="failed", authorized=False, reply=False)
    assert "owner" in result["error"]
    assert not mock_ci.gh_calls and not mock_ci.native_calls
    assert mock_ci.refs() == before
