"""
---
kind: tests
component: command-integration
purpose: Generate the source index and read an existing job report through the CLI.
tests: [ci/ci_tools/cli.py, ci/ci_tools/application/application.py, ci/ci_tools/commands/dispatcher.py]
context:
  architecture: ci/docs/architecture/execution.md
---
"""

# Run the real CLI and application with the shared mock CI environment.
# Git operations use a temporary local repository; GitHub and Woodpecker are simulated.

from ci.ci_tools.cli import main


def test_local_context_and_report_commands(mock_ci, capsys):
    """uc02-03, cli-01: Generate navigation and display an existing job without rebuilding.

    Scenario:
    - Use the committed mock checkout and run the local context command.
    - Expect the index to contain example.py and no native invocation.
    - Run one job, then report its existing output through the local CLI.
    - Expect a passing result displayed without running the native job again.
    """
    assert main(["context", "--root", str(mock_ci.checkout)]) == 0
    assert "example.py" in (mock_ci.checkout / "build/context/modules.yml").read_text()
    assert not mock_ci.native_calls
    output = mock_ci.build()
    assert main(["report", "--output", str(output)]) == 0
    assert "| Result | passed |" in capsys.readouterr().out
    assert len(mock_ci.native_calls) == 1
