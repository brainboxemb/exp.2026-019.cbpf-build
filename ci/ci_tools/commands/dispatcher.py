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
  requirements: ci/docs/design/commands.yml
---
"""

import base64
import json
import os
import subprocess
from dataclasses import asdict
from pathlib import Path
from time import perf_counter

from ..execution.job_selection import parse_selection
from ..publication.hosted_publication import process_run
from ..publication.release.operation import release
from ..reporting.build_trigger import command_origin
from ..reporting.hosted import collect
from ..reporting.layout import output_directory
from ..reporting.recorder import RunRecorder
from ..repository.cleanup.operation import delete_branch, inspect
from ..repository.github import gh_json
from ..repository.merge.operation import merge_pr
from .request import Request, authorize, job_options, parse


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
    """Submit a native CI workflow request for an authorized source.

    Implements commands-06.
    Implements commands-09.

    Args:
        repository: GitHub owner/repository identifier.
        branch: Source branch; MAIN uses its own controller, other targets use
            the reviewed commands ref.
        revision: Exact source commit expected by the receiving workflow.
        pr: PR number for a topic candidate, otherwise None.
        custom: Select the target's explicit custom job file.
        selection: Explicit native workflow names and optional test selectors.
        origin: Original authorized request metadata, independent of job selection.

    Returns:
        Request evidence with branch, revision, PR, mode and state "requested".
        This is not a workflow run ID or proof that any tests passed.

    Raises:
        ValueError: Incompatible job modes or invalid explicit selection.
        OSError: GitHub CLI cannot be started.
        subprocess.CalledProcessError: Workflow dispatch fails.

    The caller checks source identity; the receiving workflow checks it again.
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
    # MAIN is independently promoted. Keep older MAIN controllers callable
    # without pretending that they retained metadata they cannot accept.
    forward = origin is not None
    if forward and branch == "main":
        workflow = gh_json(
            "api", f"repos/{repository}/contents/.github/workflows/ci.yml?ref={revision}"
        )
        source = base64.b64decode(workflow["content"]).decode("utf-8")
        forward = "\\n      build_origin:" in source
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


def verified_merge_head(repository: str, number: int, expected: str | None) -> str:
    """Resolve the current PR head and require successful evidence for a DEV merge.

    The merge operation rechecks the head and uses GitHub's exact SHA guard.
    MAIN promotion retains its existing native status-check requirement.
    """
    pr = gh_json("api", f"repos/{repository}/pulls/{number}")
    head = pr["head"]["sha"]
    if (
        pr["number"] != number
        or pr["state"] != "open"
        or pr["base"]["repo"]["full_name"] != repository
        or pr["head"]["repo"]["full_name"] != repository
        or (expected is not None and head != expected)
    ):
        raise ValueError("Expected current same-repository PR head")
    if pr["base"]["ref"] == "dev":
        response = gh_json(
            "api", f"repos/{repository}/contents/record.json?ref=build%2Fpr-{number}"
        )
        record = json.loads(base64.b64decode(response["content"]))
        build = record.get("build") or {}
        if (
            record.get("repository") != repository
            or record.get("target") != f"build/pr-{number}"
            or record.get("requested_pr") != number
            or record.get("head_sha") != head
            or record.get("conclusion") != "success"
            or record.get("build_evidence") != "verified"
            or record.get("output_evidence") != "verified"
            or build.get("revision") != head
            or build.get("exit_code") != 0
        ):
            raise ValueError("Current PR head has no successful verified build; run its CI job")
    return head


def execute_request(
    repository: str, request: Request, recorder: RunRecorder, *, origin: dict | None = None
) -> dict:
    """Route one authorized, parsed command to its owning operation.

    Implements commands-04.

    Args:
        repository: Repository from the authenticated GitHub event.
        request: Validated action and argument tokens from parse().
        recorder: Current invocation's output directory and event recorder.
        origin: Original authorized request metadata, when available.

    Returns:
        Operation-specific evidence. Dispatch-only operations report state
        "requested"; synchronous operations return their actual result.
        A MAIN merge can succeed while its subsequent verification dispatch
        fails; that result includes an errors list.

    Raises:
        ValueError: Unsupported operation or invalid/stale source identity.
        KeyError: Required GitHub response fields are absent.
        OSError: Filesystem or process startup fails.
        subprocess.CalledProcessError: A delegated CLI invocation fails.

    Side effects depend on the command and its explicit mode. Preview must not
    apply a merge or deletion. Never interpret command tokens as shell text.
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
        expected, tail = job_options(args)
        options = (
            {"custom": True}
            if tail == ("custom",)
            else {"selection": " ".join(tail)}
            if tail
            else {}
        )
        if origin is not None:
            options["origin"] = origin
        if args[0] == "pr":
            number = int(args[1])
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
        branch = args[0]
        current = gh_json("api", f"repos/{repository}/git/ref/heads/{branch}")["object"]["sha"]
        if expected is not None and current != expected:
            raise ValueError("Branch revision changed since request")
        return dispatch_job(repository, branch, current, None, **options)
    if action == "merge":
        number = int(args[0])
        expected = args[1] if len(args) == 3 else None
        check = args[-1] in ("check", "preview")
        head = verified_merge_head(repository, number, expected)
        decision = merge_pr(repository, number, recorder, dry_run=check, expected_head=head)
        if not check and decision["target"] == "main":
            # GITHUB_TOKEN merges do not reliably create push-triggered runs.
            # Explicitly dispatch the normal CI workflow for the resulting SHA.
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
    """Process an event and retain a command report for the current attempt.

    Args:
        event: Native GitHub event, not a synthetic command string.
        event_name: Native event type used by authorize().
        attempt: Native run-attempt string.
        recorder: Fresh invocation output and event recorder.

    Returns:
        Report containing event, attempt, handler revision, duration and status.
        After authorization and parsing, include actor and request; on execution,
        include result or error. Successful dispatch means requested, not built.

    Authorization, parsing and expected operation failures produce a failed
    report. Write command.json and emit command_finished even for those failures.
    Failure to write the report itself can still propagate to the caller.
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
        report.update(request=asdict(request), actor=event["sender"]["login"], command_text=text)
        recorder.event("command_requested", **report["request"])
        options = {}
        if request.action in ("job", "merge"):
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
    """Run the command handler using the native GitHub Actions environment.

    Read the event file and invocation identity from environment variables,
    create the output directory, and print the retained report. For a parsed
    issue-comment request, post a fixed status and evidence link to that issue;
    never echo arbitrary command text or process output.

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
