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


def test_listener_imports_without_yaml():
    """Command execution and report imports do not need PyYAML."""
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys; sys.modules['yaml'] = None; "
            "from ci.ci_tools.cli import CLI; "
            "from ci.ci_tools.commands.dispatcher import CommandHandler",
        ],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
