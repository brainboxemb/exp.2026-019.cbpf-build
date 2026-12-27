"""
---
kind: tests
component: cli
purpose: Run help and reporting through the public source entry point.
tests: [ci/ci_tools/cli.py]
context:
  architecture: ci/docs/architecture/execution.md
---
"""

# Run the real CLI in a child Python process. Check help and report output
# without loading YAML or site packages where those dependencies are not needed.

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[4]


@pytest.mark.parametrize(
    "command,description,option",
    [
        ("context", "Generate the source navigation index", "--root"),
        ("hosted-publication", "Store build output or prepare Pages", "--local-source"),
    ],
)
def test_cli_help_describes_operation(command, description, option):
    """Help explains the requested operation and its options, not internal module metadata."""
    result = subprocess.run(
        ["python", "-m", "ci", command, "--help"],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    assert description in " ".join(result.stdout.split())
    assert option in result.stdout
    assert "kind:" not in result.stdout and "component:" not in result.stdout


@pytest.mark.parametrize("command", [[], ["remote"], ["check-route"]])
def test_cli_help_does_not_execute_operation(command):
    """Show command help without reading native event data or performing a repository operation."""
    result = subprocess.run(
        ["python", "-m", "ci", *command, "--help"],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    assert "usage:" in result.stdout.lower()
    if not command:
        assert all(name in result.stdout for name in ("job", "remote", "check-route"))


def test_listener_and_help_work_without_yaml():
    """Check that the context command can display help without PyYAML.

    Scenario:
    - Start a Python subprocess with the yaml module marked unavailable.
    - Import CIApplication, CLI and CommandHandler and request context --help.
    - Expect exit code 0 and a description of the source navigation command.
    """
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys; sys.modules['yaml'] = None; "
            "from ci.ci_tools.application import CIApplication; "
            "from ci.ci_tools.cli import CLI; "
            "from ci.ci_tools.commands.dispatcher import CommandHandler; "
            "CLI(CIApplication()).run(['context', '--help'])",
        ],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert "Generate the source navigation index" in result.stdout


def test_command_listener_without_site_packages(tmp_path):
    """The stable MAIN listener runs the handler and report with Python alone."""
    root = Path(__file__).resolve().parents[4]
    (tmp_path / "command.json").write_text(
        json.dumps({"status": "success", "request": {"action": "job", "args": ["dev"]}})
    )
    subprocess.run(
        [sys.executable, "-S", "-c", "from ci.ci_tools.commands.dispatcher import main"],
        cwd=root,
        check=True,
    )
    result = subprocess.run(
        [
            sys.executable,
            "-S",
            "-m",
            "ci",
            "report",
            "--kind",
            "command",
            "--output",
            str(tmp_path),
        ],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
    )
    assert "| Command | /ci job dev |" in result.stdout
