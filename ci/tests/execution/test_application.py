"""
---
kind: tests
component: cli
purpose: Check the common application entry point and the Python-only listener.
context:
  architecture: ci/docs/architecture.md
---
"""

import json
import subprocess
import sys
from unittest.mock import patch

from ci.ci_tools.application import CIApplication
from ci.ci_tools.cli import CLI
from ci.ci_tools.commands.dispatcher import CommandHandler
from ci.ci_tools.reporting.recorder import RunRecorder


def test_local_and_remote_cleanup_use_the_same_application_method(tmp_path, monkeypatch):
    """Both interfaces delegate preview to the same application instance."""
    monkeypatch.chdir(tmp_path)
    repository = "owner/repo"
    owner = {"id": 42, "type": "User", "login": "owner"}
    event = {
        "repository": {"full_name": repository, "owner": owner},
        "sender": owner,
        "action": "created",
        "comment": {"body": "/ci cleanup preview", "user": owner},
        "issue": {"number": 63},
    }
    recorder = RunRecorder(tmp_path / "remote")
    application = CIApplication()
    with patch.object(
        CIApplication, "cleanup", autospec=True, return_value={"branches": [], "errors": []}
    ) as cleanup:
        assert CLI(application).run(["cleanup", "--repo", repository]) == 0
        result = CommandHandler(event, "issue_comment", "1", recorder, application).run()
    assert result["status"] == "success"
    local, remote = cleanup.call_args_list
    assert local.args[0] is remote.args[0] is application
    assert local.args[1] == remote.args[1] == repository
    assert local.kwargs == {"apply": False, "target": None}
    assert remote.args[2] is recorder
    assert remote.kwargs == {"apply": False, "target": None, "setup_git": True}
    evidence = json.loads((local.args[2].output / "cleanup.json").read_text())
    assert evidence["repository"] == repository
    assert evidence["apply"] is False
    assert evidence["errors"] == []


def test_listener_and_help_work_without_yaml():
    """The listener and local help do not need the YAML documentation reader."""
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
    """Keep local failure evidence when the application is called directly."""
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
    """The trusted storage operation writes its runner outputs without a CLI."""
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
