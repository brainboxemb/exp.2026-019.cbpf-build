"""
---
kind: implementation
component: dispatcher
purpose: >-
  Coordinate authenticated CI commands. Authorize and parse GitHub events, verify requested
  repository revisions, dispatch read-only workflow jobs, and delegate repository mutations and
  publication to their owning modules. Retain the command outcome even on failure. A successful
  dispatch is a request, not proof of a successful build; command text is never executed as shell code.
context:
  architecture: ci/docs/architecture/commands.md
  requirements: ci/docs/requirements/commands.yml
---
"""

import json
import os
import subprocess
from dataclasses import asdict
from pathlib import Path
from time import perf_counter

from ..execution.job_selection import parse_selection
from ..publication.hosted_publication import process_run
from ..publication.release.operation import release
from ..reporting.hosted import collect
from ..reporting.layout import output_directory
from ..reporting.recorder import RunRecorder
from ..repository.cleanup.operation import delete_branch, inspect
from ..repository.github import gh_json
from ..repository.merge.operation import merge_pr
from .request import Request, authorize, parse


def dispatch_job(
    repository: str,
    branch: str,
    revision: str,
    pr: int | None,
    *,
    custom: bool = False,
    selection: str | None = None,
) -> dict:
    """Request read-only native job execution at the exact reviewed revision."""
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
    }


def execute_request(repository: str, request: Request, recorder: RunRecorder) -> dict:
    """Use a fixed mapping to existing functions; never execute request text.

    Implements commands-04.
    """
    action, args = request.action, request.args
    if action == "build":
        subprocess.run(["gh", "auth", "setup-git"], check=True, capture_output=True)
        return process_run(
            repository, int(args[1]), int(args[2]), recorder.output / "storage", operation="store"
        )
    if action == "publish":
        run, attempt = args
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
                f"run={run}",
                "-f",
                f"attempt={attempt}",
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        return {"run_id": int(run), "attempt": int(attempt), "state": "requested"}
    if action == "timing":
        return collect(repository, int(args[0]), int(args[1]))
    if action == "cleanup":
        target = (args[1], args[2]) if args[0] == "branch" else None
        mode = args[-1]
        decisions = inspect(repository, target=target) if target else inspect(repository)
        result = {"branches": [], "errors": []}
        if mode == "apply":
            subprocess.run(["gh", "auth", "setup-git"], check=True, capture_output=True)
        for decision in decisions:
            item = asdict(decision)
            item["status"] = "eligible" if decision.eligible else "kept"
            if decision.eligible and mode == "apply":
                try:
                    delete_branch(f"https://github.com/{repository}.git", decision)
                    item["status"] = "deleted"
                except (OSError, ValueError, subprocess.CalledProcessError) as exc:
                    item["status"] = "failed"
                    result["errors"].append(decision.name + ": " + str(exc))
            result["branches"].append(item)
            recorder.event("branch_decision", **item)
        return result
    if action == "job":
        tail = args[3:] if args[0] == "pr" else args[2:]
        options = (
            {"custom": True}
            if tail == ("custom",)
            else {"selection": " ".join(tail)}
            if tail
            else {}
        )
        if args[0] == "pr":
            number, revision = int(args[1]), args[2]
            pr = gh_json("api", f"repos/{repository}/pulls/{number}")
            if (
                pr["number"] != number
                or pr["state"] != "open"
                or pr["base"]["ref"] != "dev"
                or pr["base"]["repo"]["full_name"] != repository
                or pr["head"]["repo"]["full_name"] != repository
                or pr["head"]["sha"] != revision
            ):
                raise ValueError("Expected current same-repository DEV PR head")
            return dispatch_job(repository, pr["head"]["ref"], revision, number, **options)
        branch, revision = args[:2]
        current = gh_json("api", f"repos/{repository}/git/ref/heads/{branch}")["object"]["sha"]
        if current != revision:
            raise ValueError("Branch revision changed since request")
        return dispatch_job(repository, branch, revision, None, **options)
    if action == "merge":
        number, expected, mode = args
        decision = merge_pr(
            repository, int(number), recorder, dry_run=mode == "preview", expected_head=expected
        )
        if mode == "apply" and decision["target"] == "main":
            # GITHUB_TOKEN merges do not reliably create push-triggered runs.
            # Explicitly dispatch the normal CI workflow for the resulting SHA.
            try:
                decision["verification"] = dispatch_job(
                    repository, decision["target"], decision["merge_sha"], None
                )
            except (OSError, subprocess.CalledProcessError) as exc:
                decision["errors"] = ["Merge succeeded; CI dispatch failed: " + str(exc)]
        return decision
    if action == "release":
        mode, run, attempt, revision, tag = args
        notes = recorder.output / "release-notes.md"
        if mode == "draft":
            notes.write_text(
                f"Version {tag}\n\nVerified MAIN commit: {revision}\n"
                f"Build run: {run}, attempt: {attempt}\n",
                encoding="utf-8",
            )
        return release(
            repository,
            int(run),
            int(attempt),
            revision,
            tag,
            recorder.output / "release",
            draft=mode == "draft",
            notes=notes,
        )
    raise ValueError("Unsupported request")


def handle(event: dict, event_name: str, attempt: str, recorder: RunRecorder) -> dict:
    """Authorize, execute once, and persist the actual result even on failure."""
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
        report.update(request=asdict(request), actor=event["sender"]["login"])
        recorder.event("command_requested", **report["request"])
        result = execute_request(event["repository"]["full_name"], request, recorder)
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
    """Read the native event file, return result via artifact and PR comment."""
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
    recorder = RunRecorder(output_directory("commands"))
    report = handle(
        event, os.environ["GITHUB_EVENT_NAME"], os.environ["GITHUB_RUN_ATTEMPT"], recorder
    )
    print(json.dumps(report, indent=2))
    if os.environ["GITHUB_EVENT_NAME"] == "issue_comment" and "actor" in report:
        # Fixed format; do not copy request strings or arbitrary process output.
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
