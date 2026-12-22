"""Run authenticated requests using the active trusted command implementation.

---
kind: implementation
component: dispatcher
purpose: "Run authenticated requests using existing adapters on trusted MAIN code."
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

from .request import Request, authorize, parse
from ..adapters.cleanup import inspect, delete_branch
from ..adapters.github import gh_json, merge_pr
from ..adapters.release import release
from ..reporting.hosted import collect
from ..reporting.recorder import RunRecorder
from ..reporting.layout import output_directory


def dispatch_build(repository: str, branch: str, scope: str, revision: str) -> dict:
    """Request native read-only CI, pinned to the observed branch revision."""
    subprocess.run(["gh", "workflow", "run", "ci.yml", "--repo", repository,
                    "--ref", branch, "-f", f"scope={scope}",
                    "-f", f"expected_revision={revision}"],
                   check=True, capture_output=True, text=True)
    return {"branch": branch, "scope": scope, "revision": revision, "state": "requested"}


def dispatch_job(repository: str, branch: str, revision: str, pr: int | None) -> dict:
    """Request read-only native job execution at the exact reviewed revision."""
    subprocess.run(["gh", "workflow", "run", "ci.yml", "--repo", repository,
                    "--ref", branch, "-f", "target=job",
                    "-f", f"expected_revision={revision}", "-f", f"pr={pr or ''}"],
                   check=True, capture_output=True, text=True)
    return {"branch": branch, "revision": revision, "pr": pr, "state": "requested"}


def execute_request(repository: str, request: Request, recorder: RunRecorder) -> dict:
    """Use a fixed mapping to existing functions; never execute request text."""
    action, args = request.action, request.args
    if action == "timing":
        return collect(repository, int(args[0]), int(args[1]))
    if action == "cleanup":
        decisions = inspect(repository)
        result = {"branches": [], "errors": []}
        if args[0] == "apply":
            subprocess.run(["gh", "auth", "setup-git"], check=True, capture_output=True)
        for decision in decisions:
            item = asdict(decision)
            item["status"] = "eligible" if decision.eligible else "kept"
            if decision.eligible and args[0] == "apply":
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
        if args[0] == "pr":
            number, revision = int(args[1]), args[2]
            pr = gh_json("api", f"repos/{repository}/pulls/{number}")
            if (pr["number"] != number or pr["state"] != "open"
                    or pr["base"]["ref"] != "dev"
                    or pr["base"]["repo"]["full_name"] != repository
                    or pr["head"]["repo"]["full_name"] != repository
                    or pr["head"]["sha"] != revision):
                raise ValueError("Expected current same-repository DEV PR head")
            return dispatch_job(repository, pr["head"]["ref"], revision, number)
        revision = args[1]
        current = gh_json("api", f"repos/{repository}/git/ref/heads/dev")["object"]["sha"]
        if current != revision:
            raise ValueError("DEV revision changed since request")
        return dispatch_job(repository, "dev", revision, None)
    if action == "build":
        branch, scope = args
        revision = gh_json("api", f"repos/{repository}/git/ref/heads/{branch}")["object"]["sha"]
        return dispatch_build(repository, branch, scope, revision)
    if action == "merge":
        number, expected, mode = args
        decision = merge_pr(repository, int(number), recorder, dry_run=mode == "preview",
                            expected_head=expected)
        if mode == "apply" and decision["target"] == "main":
            # GITHUB_TOKEN merges do not reliably create push-triggered runs.
            # Explicitly dispatch the normal CI workflow for the resulting SHA.
            try:
                decision["verification"] = dispatch_build(repository, decision["target"], "all",
                                                          decision["merge_sha"])
            except (OSError, subprocess.CalledProcessError) as exc:
                decision["errors"] = ["Merge succeeded; CI dispatch failed: " + str(exc)]
        return decision
    if action == "release":
        mode, run, attempt, revision, tag = args
        notes = recorder.output / "release-notes.md"
        if mode == "draft":
            notes.write_text(f"Version {tag}\n\nVerified MAIN commit: {revision}\n"
                             f"Build run: {run}, attempt: {attempt}\n", encoding="utf-8")
        return release(repository, int(run), int(attempt), revision, tag,
                       recorder.output / "release", draft=mode == "draft", notes=notes)
    raise ValueError("Unsupported request")


def handle(event: dict, event_name: str, attempt: str, recorder: RunRecorder) -> dict:
    """Authorize, execute once, and persist the actual result even on failure."""
    start = perf_counter()
    report = {"event": event_name, "attempt": attempt, "status": "failed",
              "handler_revision": os.getenv("COMMAND_REVISION")}
    try:
        text = authorize(event, event_name, attempt)
        request = parse(text)
        report.update(request=asdict(request), actor=event["sender"]["login"])
        recorder.event("command_requested", **report["request"])
        result = execute_request(event["repository"]["full_name"], request, recorder)
        report["result"] = result
        report["status"] = "failed" if result.get("errors") or result.get("status") == "failed" else "success"
    except (OSError, KeyError, ValueError, subprocess.CalledProcessError) as exc:
        report["error"] = str(exc)
    finally:
        report["duration_s"] = perf_counter() - start
        (recorder.output / "command.json").write_text(json.dumps(report, indent=2) + "\n",
                                                      encoding="utf-8")
        recorder.event("command_finished", status=report["status"], duration_s=report["duration_s"])
    return report


def main() -> int:
    """Read the native event file, return result via artifact and PR comment."""
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
    recorder = RunRecorder(output_directory("commands"))
    report = handle(event, os.environ["GITHUB_EVENT_NAME"], os.environ["GITHUB_RUN_ATTEMPT"], recorder)
    print(json.dumps(report, indent=2))
    if os.environ["GITHUB_EVENT_NAME"] == "issue_comment" and "actor" in report:
        # Fixed format; do not copy request strings or arbitrary process output.
        repository = event["repository"]["full_name"]
        url = f"{os.environ['GITHUB_SERVER_URL']}/{repository}/actions/runs/{os.environ['GITHUB_RUN_ID']}"
        body = f"CI command {report['status']}. [Run and command evidence]({url})."
        subprocess.run(["gh", "api", "--method", "POST",
                        f"repos/{repository}/issues/{event['issue']['number']}/comments",
                        "-f", f"body={body}"], check=True, capture_output=True, text=True)
    return int(report["status"] != "success")
