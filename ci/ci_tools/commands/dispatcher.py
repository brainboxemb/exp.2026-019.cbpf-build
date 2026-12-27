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
from ..storage.hosted import store_run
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


def dispatch_job(
    repository: str,
    branch: str,
    revision: str,
    pr: int | None,
    *,
    custom: bool = False,
    selection: str | None = None,
    origin: dict | None = None,
) -> dict:
    """Start ci.yml for the requested branch and commit.

    Implements commands-06.
    Implements commands-09.

    Args:
        repository: GitHub owner/repository identifier.
        branch: Branch to build. Run ci.yml from main for MAIN, or commands for PR and DEV.
        revision: Commit SHA that ci.yml must check out.
        pr: Pull request number, or None for a branch build.
        custom: Use job.pr.yml or job.dev.yml instead of the standard job.
        selection: Workflow names and optional test selectors from the command.
        origin: Original command, requester and request link, if available.

    Returns:
        Dictionary with branch, revision, PR, mode and state "requested".
        This is not a workflow run ID or proof that any tests passed.

    Raises:
        ValueError: Incompatible job modes or invalid explicit selection.
        OSError: GitHub CLI cannot be started.
        subprocess.CalledProcessError: Workflow dispatch fails.

    The caller checks the branch or PR head; ci.yml checks the SHA again before building.
    """
    if (branch == "main" and (custom or selection is not None)) or (
        custom and selection is not None
    ):
        raise ValueError("Incompatible job selection")
    if selection is not None:
        parse_selection(selection)
    mode = (
        "main"
        if branch == "main"
        else "selection"
        if selection is not None
        else "custom"
        if custom
        else "job"
    )
    # Older ci.yml files on MAIN lack the build_origin input.
    # GitHub rejects unknown inputs, so send it only if the file supports it.
    forward = origin is not None
    if forward and branch == "main":
        workflow = gh_json(
            "api", f"repos/{repository}/contents/.github/workflows/ci.yml?ref={revision}"
        )
        source = base64.b64decode(workflow["content"]).decode("utf-8")
        forward = "\n      build_origin:" in source
    subprocess.run(
        [
            "gh",
            "workflow",
            "run",
            "ci.yml",
            "--repo",
            repository,
            "--ref",
            "main" if branch == "main" else "commands",
            "-f",
            f"target={mode}",
            "-f",
            f"expected_revision={revision}",
            *(
                []
                if branch == "main"
                else ["-f", f"source_branch={branch}", "-f", f"pr={pr or ''}"]
            ),
            *([] if selection is None else ["-f", f"selection={selection}"]),
            *(
                ["-f", "build_origin=" + json.dumps(origin, separators=(",", ":"))]
                if forward
                else []
            ),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    return {
        "branch": branch,
        "revision": revision,
        "pr": pr,
        "mode": "selection" if selection is not None else "custom" if custom else "standard",
        **({"selection": selection} if selection is not None else {}),
        "state": "requested",
        **({"origin_forwarded": forward} if origin is not None else {}),
    }


def execute_request(
    repository: str, request: Request, recorder: RunRecorder, *, origin: dict | None = None
) -> dict:
    """Run the requested /ci command after it has been checked and parsed.

    Implements commands-04.

    Args:
        repository: Repository named in the authorized GitHub event.
        request: Command name and arguments returned by parse().
        recorder: Logger and output directory for this command.
        origin: Original command, requester and request link, if available.

    Returns:
        The result of the command. Commands that start a workflow return
        state "requested"; commands that finish here return their result.
        A MAIN merge can succeed while its subsequent verification dispatch
        fails; that result includes an errors list.

    Raises:
        ValueError: Unknown command or a branch or PR head that no longer matches.
        KeyError: Required GitHub response fields are absent.
        OSError: Filesystem or process startup fails.
        subprocess.CalledProcessError: An external command fails.

    A preview never merges a PR or deletes a branch. Pass command arguments
    directly to subprocess.run(), not through a shell.
    """
    args = request.arguments
    if isinstance(args, AttemptArguments) and request.action is CommandAction.BUILD:
        subprocess.run(["gh", "auth", "setup-git"], check=True, capture_output=True)
        return store_run(
            repository, args.run, args.attempt, recorder.output / "storage", operation="store"
        )
    if isinstance(args, AttemptArguments) and request.action is CommandAction.PUBLISH:
        subprocess.run(
            [
                "gh",
                "workflow",
                "run",
                "publication.yml",
                "--repo",
                repository,
                "--ref",
                "main",
                "-f",
                "operation=publish",
                "-f",
                f"run={args.run}",
                "-f",
                f"attempt={args.attempt}",
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        return {"run_id": args.run, "attempt": args.attempt, "state": "requested"}
    if isinstance(args, AttemptArguments) and request.action is CommandAction.TIMING:
        return collect(repository, args.run, args.attempt)
    if isinstance(args, CleanupArguments):
        return cleanup(repository, recorder, apply=args.apply, target=args.target, setup_git=True)
    if isinstance(args, JobArguments):
        expected = args.expected_revision
        options = {}
        if args.mode is JobMode.CUSTOM:
            options["custom"] = True
        elif args.mode is JobMode.SELECTION:
            options["selection"] = args.selection
        if origin is not None:
            options["origin"] = origin
        if args.target is JobTarget.PR:
            number = args.pr
            pr = gh_json("api", f"repos/{repository}/pulls/{number}")
            if (
                pr["number"] != number
                or pr["state"] != "open"
                or pr["base"]["ref"] != "dev"
                or pr["base"]["repo"]["full_name"] != repository
                or pr["head"]["repo"]["full_name"] != repository
                or (expected is not None and pr["head"]["sha"] != expected)
            ):
                raise ValueError("Expected current same-repository DEV PR head")
            return dispatch_job(repository, pr["head"]["ref"], pr["head"]["sha"], number, **options)
        branch = args.target.value
        current = gh_json("api", f"repos/{repository}/git/ref/heads/{branch}")["object"]["sha"]
        if expected is not None and current != expected:
            raise ValueError("Branch revision changed since request")
        return dispatch_job(repository, branch, current, None, **options)
    if isinstance(args, MergeArguments):
        decision = merge_pr(
            repository,
            args.number,
            recorder,
            dry_run=args.dry_run,
            expected_head=args.expected_head,
        )
        if not args.dry_run and decision["target"] == "main":
            # A merge made with GITHUB_TOKEN may not trigger a push build.
            # Start ci.yml for the new MAIN commit ourselves.
            try:
                promotion = (
                    {"origin": {**origin, "trigger": "promotion_verification"}}
                    if origin is not None
                    else {}
                )
                decision["verification"] = dispatch_job(
                    repository, decision["target"], decision["merge_sha"], None, **promotion
                )
            except (OSError, subprocess.CalledProcessError) as exc:
                decision["errors"] = ["Merge succeeded; CI dispatch failed: " + str(exc)]
        return decision
    if isinstance(args, ReleaseArguments):
        notes = recorder.output / "release-notes.md"
        if args.draft:
            notes.write_text(
                f"Version {args.tag}\n\nVerified MAIN commit: {args.revision}\n"
                f"Build run: {args.attempt.run}, attempt: {args.attempt.attempt}\n",
                encoding="utf-8",
            )
        return release(
            repository,
            args.attempt.run,
            args.attempt.attempt,
            args.revision,
            args.tag,
            recorder.output / "release",
            draft=args.draft,
            notes=notes,
        )
    raise ValueError("Unsupported request")


def handle(event: dict, event_name: str, attempt: str, recorder: RunRecorder) -> dict:
    """Check a GitHub event, run its command and write command.json.

    Implements commands-02.

    Args:
        event: GitHub event payload, including the sender and request.
        event_name: GitHub event type, such as issue_comment.
        attempt: GitHub Actions run-attempt number as a string.
        recorder: Logger and new output directory for this command.

    Returns:
        Report containing event, attempt, handler revision, duration and status.
        After authorization and parsing, include actor and request; on execution,
        include result or error. Successful dispatch means requested, not built.

    Write command.json and log command_finished even if a command is refused
    or fails. If writing the report fails, raise that error.
    """
    start = perf_counter()
    report = {
        "event": event_name,
        "attempt": attempt,
        "status": "failed",
        "handler_revision": os.getenv("COMMAND_REVISION"),
    }
    try:
        text = authorize(event, event_name, attempt)
        request = parse(text)
        report.update(
            request=request.to_report(), actor=event["sender"]["login"], command_text=text
        )
        recorder.event("command_requested", **report["request"])
        options = {}
        if request.action in (CommandAction.JOB, CommandAction.MERGE):
            origin = command_origin(event, event_name, text, request.reason, os.environ)
            report["build_origin"] = origin
            options["origin"] = origin
        result = execute_request(event["repository"]["full_name"], request, recorder, **options)
        report["result"] = result
        report["status"] = (
            "failed" if result.get("errors") or result.get("status") == "failed" else "success"
        )
    except (OSError, KeyError, ValueError, subprocess.CalledProcessError) as exc:
        report["error"] = str(exc)
    finally:
        report["duration_s"] = perf_counter() - start
        (recorder.output / "command.json").write_text(
            json.dumps(report, indent=2) + "\n", encoding="utf-8"
        )
        recorder.event("command_finished", status=report["status"], duration_s=report["duration_s"])
    return report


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
    report = handle(
        event, os.environ["GITHUB_EVENT_NAME"], os.environ["GITHUB_RUN_ATTEMPT"], recorder
    )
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
