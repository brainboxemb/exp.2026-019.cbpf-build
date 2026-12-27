"""
---
kind: tests
component: dispatcher
purpose: Verify command authorization and report writing independently of the application.
tests: [ci/ci_tools/commands/dispatcher.py]
context:
  architecture: ci/docs/architecture/commands.md
---
"""

# Supply GitHub event data and simulate CIApplication.execute_remote.
# Verify which events reach the application and what the handler records.

import json
from unittest.mock import patch

import pytest

from ci.ci_tools.application import CIApplication
from ci.ci_tools.commands.dispatcher import CommandHandler
from ci.ci_tools.commands.request import parse
from ci.ci_tools.reporting.recorder import RunRecorder
from ci.tests.support.commands import REPO, REV, event


@pytest.mark.parametrize(
    "payload,attempt",
    [
        (event("/ci cleanup apply", user_id=7), "1"),
        (event("/ci cleanup apply", user_type="Bot"), "1"),
        (event("/ci cleanup apply", action="edited"), "1"),
        (event("/ci cleanup apply"), "2"),
        (event("/ci shell ls"), "1"),
    ],
)
def test_rejected_requests_do_not_execute(tmp_path, payload, attempt):
    """Reject unauthorized or invalid command events without executing their action."""
    recorder = RunRecorder(tmp_path / "run")
    with patch("ci.ci_tools.application.CIApplication.execute_remote") as execute:
        result = CommandHandler(payload, "issue_comment", attempt, recorder).run()
    execute.assert_not_called()
    assert result["status"] == "failed"
    assert json.loads((recorder.output / "command.json").read_text()) == result


def test_manual_request(tmp_path):
    """Execute an authorized manual cleanup preview request."""
    payload = event("")
    payload["inputs"] = {"command": "/ci cleanup preview"}
    recorder = RunRecorder(tmp_path / "run")
    with patch(
        "ci.ci_tools.application.CIApplication.execute_remote", return_value={"branches": []}
    ) as execute:
        result = CommandHandler(payload, "workflow_dispatch", "1", recorder).run()
    assert result["status"] == "success"
    execute.assert_called_once_with(REPO, recorder, parse("/ci cleanup preview"), origin=None)


def test_handler_revision_in_evidence(tmp_path, monkeypatch):
    """commands-02, sys04-05: Retain the active command implementation SHA."""
    monkeypatch.setenv("COMMAND_REVISION", REV)
    recorder = RunRecorder(tmp_path / "run")
    with patch(
        "ci.ci_tools.application.CIApplication.execute_remote", return_value={"branches": []}
    ):
        result = CommandHandler(event("/ci cleanup preview"), "issue_comment", "1", recorder).run()
    assert result["handler_revision"] == REV
    assert json.loads((recorder.output / "command.json").read_text())["handler_revision"] == REV


def test_command_handlers_keep_reports_separate(tmp_path):
    """commands-02: An unauthorized event cannot reuse another handler's authorization."""
    allowed = CommandHandler(
        event("/ci cleanup preview"), "issue_comment", "1", RunRecorder(tmp_path / "allowed")
    )
    refused = CommandHandler(
        event("/ci cleanup apply", user_id=7),
        "issue_comment",
        "1",
        RunRecorder(tmp_path / "refused"),
    )
    with patch(
        "ci.ci_tools.application.CIApplication.execute_remote",
        autospec=True,
        return_value={"branches": []},
    ) as execute:
        first = allowed.run()
        second = refused.run()
    assert first["status"] == "success"
    assert second["status"] == "failed"
    assert "request" not in second
    application = execute.call_args.args[0]
    assert isinstance(application, CIApplication)
    execute.assert_called_once_with(
        application, REPO, allowed.recorder, parse("/ci cleanup preview"), origin=None
    )
    assert json.loads((allowed.recorder.output / "command.json").read_text())["status"] == "success"
    assert json.loads((refused.recorder.output / "command.json").read_text()) == second
