"""
---
kind: implementation
component: dispatcher
purpose: >-
  Read /ci commands from GitHub events, check who sent them, and call the matching Python
  function or GitHub workflow. Write the result to command.json, including errors.
context:
  architecture: ci/docs/architecture/commands.md
  requirements: ci/docs/design/commands.yml
---
"""

import base64
import json
import os
import subprocess
from dataclasses import dataclass
from pathlib import Path
from time import perf_counter

from ..execution.job_selection import parse_selection
from ..publication.release.operation import release
from ..reporting.build_trigger import command_origin
from ..reporting.hosted import collect
from ..reporting.layout import output_directory
from ..reporting.recorder import RunRecorder
from ..repository.cleanup.operation import cleanup
from ..repository.github import gh_json
from ..repository.merge.operation import merge_pr
from ..storage.hosted import BuildStorage, StorageMode
from .arguments import (
    AttemptArguments,
    CleanupArguments,
    CommandAction,
    JobArguments,
    JobMode,
    JobTarget,
    MergeArguments,
    ReleaseArguments,
)
from .request import Request, authorize, parse


@dataclass(frozen=True)
class WorkflowDispatch:
    """One GitHub workflow request and its named inputs."""

    repository: str
    workflow: str
    ref: str
    inputs: dict[str, str]

    def run(self) -> None:
        """Pass each input to gh as a separate argument, without a shell."""
        command = [
            "gh",
            "workflow",
            "run",
            self.workflow,
            "--repo",
            self.repository,
            "--ref",
            self.ref,
        ]
        for name, value in self.inputs.items():
            command.extend(("-f", f"{name}={value}"))
        subprocess.run(command, check=True, capture_output=True, text=True)


@dataclass(frozen=True)
class JobDispatch:
    """Start a CI job at an already resolved source commit."""

    repository: str
    branch: str
    revision: str
    pr: int | None
    mode: JobMode = JobMode.STANDARD
    selection: str | None = None
    origin: dict | None = None

    def __post_init__(self) -> None:
        main_mode_invalid = self.branch == "main" and self.mode is not JobMode.STANDARD
        selected = self.mode is JobMode.SELECTION
        if main_mode_invalid or selected != (self.selection is not None):
            raise ValueError("Incompatible job selection")
        if self.selection is not None:
            parse_selection(self.selection)

    def _can_forward_origin(self) -> bool:
        if self.origin is None:
            return False
        if self.branch != "main":
            return True
        # MAIN may still use the workflow from before build_origin was added.
        workflow = gh_json(
            "api",
            f"repos/{self.repository}/contents/.github/workflows/ci.yml?ref={self.revision}",
        )
        source = base64.b64decode(workflow["content"]).decode("utf-8")
        return "\n      build_origin:" in source

    def run(self) -> dict:
        """Dispatch the requested job and report the inputs, not a build result.

        Implements commands-06.
        Implements commands-09.
        """
        main = self.branch == "main"
        target = "job" if self.mode is JobMode.STANDARD else self.mode.value
        inputs = {"target": "main" if main else target, "expected_revision": self.revision}
        if not main:
            inputs.update(source_branch=self.branch, pr=str(self.pr or ""))
        if self.selection is not None:
            inputs["selection"] = self.selection
        forward = self._can_forward_origin()
        if forward:
            inputs["build_origin"] = json.dumps(self.origin, separators=(",", ":"))
        WorkflowDispatch(self.repository, "ci.yml", "main" if main else "commands", inputs).run()
        report = {
            "branch": self.branch,
            "revision": self.revision,
            "pr": self.pr,
            "mode": self.mode.value,
            "state": "requested",
        }
        if self.selection is not None:
            report["selection"] = self.selection
        if self.origin is not None:
            report["origin_forwarded"] = forward
        return report


class CommandExecutor:
    """Execute a parsed command for one repository and record its output."""

    def __init__(self, repository: str, recorder: RunRecorder) -> None:
        self.repository = repository
        self.recorder = recorder

    def run(self, request: Request, *, origin: dict | None = None) -> dict:
        """Call the operation for the checked command arguments."""
        args = request.arguments
        match args:
            case JobArguments():
                return self._job(args, origin)
            case MergeArguments():
                return self._merge(args, origin)
            case CleanupArguments():
                return cleanup(
                    self.repository,
                    self.recorder,
                    apply=args.apply,
                    target=args.target,
                    setup_git=True,
                )
            case ReleaseArguments():
                return self._release(args)
            case AttemptArguments():
                return self._attempt(request.action, args)
        raise ValueError("Unsupported request")

    def _attempt(self, action: CommandAction, args: AttemptArguments) -> dict:
        """Read timing, restore build files or request Pages for the selected run.

        Implements commands-04.
        Implements commands-06.
        """
        match action:
            case CommandAction.BUILD:
                subprocess.run(["gh", "auth", "setup-git"], check=True, capture_output=True)
                return BuildStorage(
                    self.repository,
                    args.run,
                    args.attempt,
                    self.recorder.output / "storage",
                    mode=StorageMode.RECOVERY,
                ).run()
            case CommandAction.PUBLISH:
                WorkflowDispatch(
                    self.repository,
                    "publication.yml",
                    "main",
                    {"operation": "publish", "run": str(args.run), "attempt": str(args.attempt)},
                ).run()
                return {"run_id": args.run, "attempt": args.attempt, "state": "requested"}
            case CommandAction.TIMING:
                return collect(self.repository, args.run, args.attempt)
        raise ValueError("Unsupported request")

    def _job(self, args: JobArguments, origin: dict | None) -> dict:
        """Find the current source and start only the requested job."""
        branch, revision = self._source(args)
        return JobDispatch(
            self.repository,
            branch,
            revision,
            args.pr,
            mode=args.mode,
            selection=args.selection,
            origin=origin,
        ).run()

    def _source(self, args: JobArguments) -> tuple[str, str]:
        """Resolve the current PR head or integrated branch, rejecting changed SHAs."""
        expected = args.expected_revision
        if args.target is JobTarget.PR:
            pr = gh_json("api", f"repos/{self.repository}/pulls/{args.pr}")
            if (
                pr["number"] != args.pr
                or pr["state"] != "open"
                or pr["base"]["ref"] != "dev"
                or pr["base"]["repo"]["full_name"] != self.repository
                or pr["head"]["repo"]["full_name"] != self.repository
                or (expected is not None and pr["head"]["sha"] != expected)
            ):
                raise ValueError("Expected current same-repository DEV PR head")
            return pr["head"]["ref"], pr["head"]["sha"]
        branch = args.target.value
        ref = gh_json("api", f"repos/{self.repository}/git/ref/heads/{branch}")
        revision = ref["object"]["sha"]
        if expected is not None and revision != expected:
            raise ValueError("Branch revision changed since request")
        return branch, revision

    def _merge(self, args: MergeArguments, origin: dict | None) -> dict:
        """Merge the checked PR; only a MAIN merge starts a verification job."""
        decision = merge_pr(
            self.repository,
            args.number,
            self.recorder,
            dry_run=args.dry_run,
            expected_head=args.expected_head,
        )
        if not args.dry_run and decision["target"] == "main":
            # A GITHUB_TOKEN merge may not trigger a push build.
            try:
                promotion = (
                    {**origin, "trigger": "promotion_verification"} if origin is not None else None
                )
                decision["verification"] = JobDispatch(
                    self.repository,
                    decision["target"],
                    decision["merge_sha"],
                    None,
                    origin=promotion,
                ).run()
            except (OSError, subprocess.CalledProcessError) as exc:
                decision["errors"] = ["Merge succeeded; CI dispatch failed: " + str(exc)]
        return decision

    def _release(self, args: ReleaseArguments) -> dict:
        notes = self.recorder.output / "release-notes.md"
        if args.draft:
            notes.write_text(
                f"Version {args.tag}\n\nVerified MAIN commit: {args.revision}\n"
                f"Build run: {args.attempt.run}, attempt: {args.attempt.attempt}\n",
                encoding="utf-8",
            )
        return release(
            self.repository,
            args.attempt.run,
            args.attempt.attempt,
            args.revision,
            args.tag,
            self.recorder.output / "release",
            draft=args.draft,
            notes=notes,
        )


class CommandHandler:
    """Handle one GitHub event and write its command report."""

    def __init__(self, event: dict, event_name: str, attempt: str, recorder: RunRecorder) -> None:
        self.event = event
        self.event_name = event_name
        self.attempt = attempt
        self.recorder = recorder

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
        executor = CommandExecutor(self.event["repository"]["full_name"], self.recorder)
        result = executor.run(request, origin=origin)
        report["result"] = result
        report["status"] = (
            "failed" if result.get("errors") or result.get("status") == "failed" else "success"
        )


def main() -> int:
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
        event, os.environ["GITHUB_EVENT_NAME"], os.environ["GITHUB_RUN_ATTEMPT"], recorder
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
