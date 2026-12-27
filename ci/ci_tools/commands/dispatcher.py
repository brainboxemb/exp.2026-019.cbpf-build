"""
---
kind: implementation
component: dispatcher
purpose: >-
  Read /ci commands from GitHub events, check who sent them and pass the request to CIApplication.
  Write the result to command.json, including errors.
context:
  architecture: ci/docs/architecture/commands.md
  requirements: ci/docs/design/commands.yml
---
"""

import json
import os
import subprocess
from pathlib import Path
from time import perf_counter

from ..application import CIApplication
from ..application.model import CommandAction
from ..reporting.build_trigger import command_origin
from ..reporting.layout import output_directory
from ..reporting.recorder import RunRecorder
from .request import authorize, parse


class CommandHandler:
    """Handle one GitHub event and write its command report."""

    def __init__(
        self,
        event: dict,
        event_name: str,
        attempt: str,
        recorder: RunRecorder,
        application: CIApplication | None = None,
    ) -> None:
        self.event = event
        self.event_name = event_name
        self.attempt = attempt
        self.recorder = recorder
        self.application = application if application is not None else CIApplication()

    def run(self) -> dict:
        """Authorize and execute the command; retain the result even on failure.

        Implements commands-02.
        """
        start = perf_counter()
        report = {
            "event": self.event_name,
            "attempt": self.attempt,
            "status": "failed",
            "handler_revision": os.getenv("COMMAND_REVISION"),
        }
        try:
            self._execute(report)
        except (OSError, KeyError, ValueError, subprocess.CalledProcessError) as exc:
            report["error"] = str(exc)
        finally:
            report["duration_s"] = perf_counter() - start
            (self.recorder.output / "command.json").write_text(
                json.dumps(report, indent=2) + "\n", encoding="utf-8"
            )
            self.recorder.event(
                "command_finished", status=report["status"], duration_s=report["duration_s"]
            )
        return report

    def _execute(self, report: dict) -> None:
        text = authorize(self.event, self.event_name, self.attempt)
        request = parse(text)
        report.update(
            request=request.to_report(), actor=self.event["sender"]["login"], command_text=text
        )
        self.recorder.event("command_requested", **report["request"])
        origin = None
        if request.action in (CommandAction.JOB, CommandAction.MERGE):
            origin = command_origin(self.event, self.event_name, text, request.reason, os.environ)
            report["build_origin"] = origin
        result = self.application.execute_remote(
            self.event["repository"]["full_name"], self.recorder, request, origin=origin
        )
        report["result"] = result
        report["status"] = (
            "failed" if result.get("errors") or result.get("status") == "failed" else "success"
        )


def main(application: CIApplication | None = None) -> int:
    """Run the command handler from GitHub Actions.

    Read GITHUB_EVENT_PATH and the run variables, create the output directory,
    and print command.json. For a valid issue-comment command, post its status
    and run link back to the issue. Do not copy command text or subprocess output.

    Returns:
        0 for a successful command result, 1 for a failed command result.
        Startup, report-write or comment-posting failures may propagate.
    """
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
    recorder = RunRecorder(output_directory("commands"))
    report = CommandHandler(
        event,
        os.environ["GITHUB_EVENT_NAME"],
        os.environ["GITHUB_RUN_ATTEMPT"],
        recorder,
        application,
    ).run()
    print(json.dumps(report, indent=2))
    if os.environ["GITHUB_EVENT_NAME"] == "issue_comment" and "actor" in report:
        # Reply with status and a run link only, not the command or its output.
        repository = event["repository"]["full_name"]
        url = f"{os.environ['GITHUB_SERVER_URL']}/{repository}/actions/runs/{os.environ['GITHUB_RUN_ID']}"
        body = f"CI command {report['status']}. [Run and command evidence]({url})."
        subprocess.run(
            [
                "gh",
                "api",
                "--method",
                "POST",
                f"repos/{repository}/issues/{event['issue']['number']}/comments",
                "-f",
                f"body={body}",
            ],
            check=True,
            capture_output=True,
            text=True,
        )
    return int(report["status"] != "success")
