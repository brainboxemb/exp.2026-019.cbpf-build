"""
---
kind: tests
component: cli
purpose: Check application reports and the Python-only listener.
context:
  architecture: ci/docs/architecture.md
---
"""

# Call CIApplication directly with temporary files and simulated GitHub events.
# Check that a failed cleanup leaves an error report and that storage writes the
# runner outputs and summary without needing the command-line interface.
# A separate process checks that CLI help and listener imports need no YAML reader.

import json
import subprocess
import sys
from unittest.mock import patch

from ci.ci_tools.application import CIApplication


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


def test_application_retains_cleanup_failure_without_cli(tmp_path, monkeypatch):
    """Check that a failed cleanup writes a report and event log without the CLI.

    Scenario:
    - Use a temporary working directory and call cleanup for owner/repo in preview mode.
    - Simulate a cleanup failure by raising ValueError("Invalid branch").
    - Expect the returned report to contain that error and the saved cleanup.json
      to contain the same report.
    - Expect logs/events.jsonl to contain cleanup_started and cleanup_finished,
      with one error recorded in the final event.
    """
    monkeypatch.chdir(tmp_path)
    application = CIApplication()
    with patch.object(application, "cleanup", side_effect=ValueError("Invalid branch")):
        report = application.run_cleanup("owner/repo", apply=False)
    assert report["errors"] == ["Invalid branch"]
    (saved,) = tmp_path.glob("build/commands/*/cleanup.json")
    assert json.loads(saved.read_text()) == report
    log = (saved.parent / "logs/events.jsonl").read_text()
    events = [json.loads(line) for line in log.splitlines()]
    assert [event["event"] for event in events] == ["cleanup_started", "cleanup_finished"]
    assert events[-1]["errors"] == 1


def test_application_writes_publication_outputs_without_cli(tmp_path):
    """Check the GitHub output and summary when a build is stored without Pages.

    Scenario:
    - Supply a trusted workflow_dispatch event for owner/repo, run 42, attempt 1.
    - Simulate successful build storage with Pages disabled, one build/dev snapshot
      and a report artifact of 100 bytes.
    - Call hosted_publication in basic mode, without the CLI.
    - Expect the same storage report and the exact run arguments to reach storage.
    - Expect pages_ready=false and a summary naming the status, publisher revision,
      build ref, artifact size and that no rebuild is needed.
    """
    event = tmp_path / "event.json"
    event.write_text(json.dumps({"repository": {"full_name": "owner/repo"}}))
    output = tmp_path / "github-output"
    summary = tmp_path / "summary.md"
    application = CIApplication(
        {
            "GITHUB_EVENT_PATH": str(event),
            "GITHUB_EVENT_NAME": "workflow_dispatch",
            "GITHUB_REF": "refs/heads/commands",
            "GITHUB_RUN_ID": "42",
            "GITHUB_RUN_ATTEMPT": "1",
            "GITHUB_OUTPUT": str(output),
            "GITHUB_STEP_SUMMARY": str(summary),
            "PUBLICATION_REVISION": "abc",
        }
    )
    report = {
        "status": "success",
        "pages_state": "disabled",
        "snapshots": {"build/dev": {"sha": "a" * 40}},
        "artifacts": [{"name": "report", "downloaded_bytes": 100}],
    }
    destination = tmp_path / "storage"
    with patch.object(application, "store_build", return_value=report) as store:
        assert application.hosted_publication(destination, basic=True, local_source=None) == report
    store.assert_called_once_with(
        "owner/repo", 42, 1, destination, within_run=True, local_source=None, build_outcome=None
    )
    assert output.read_text() == "pages_ready=false\n"
    text = summary.read_text()
    assert "Status: success — Pages: disabled" in text
    assert "Publisher revision: abc" in text
    assert "build/dev: " in text
    assert "report: 100 bytes" in text
    assert "No rebuild is needed." in text
