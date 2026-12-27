"""
---
kind: implementation
component: cleanup
purpose: >-
  List branches and pull requests, then decide which branches can be deleted.
  Delete only on apply, using the checked branch SHA to prevent deleting newer commits.
context:
  architecture: ci/docs/architecture/execution.md
  requirements: ci/docs/design/cleanup.yml
---
"""

import argparse
import base64
import json
import re
import subprocess
from dataclasses import replace
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from ...documentation.context_layout import CURRENT_LAYOUT
from ...documentation.header import module_purpose
from ...reporting.recorder import RunRecorder
from ...storage.refs import run_branch, snapshot_message
from ..github import gh_json
from .policy import BranchDecision, SnapshotCheck, cleanup_plan


def pages(endpoint: str) -> list[dict]:
    """Fetch every API results page or raise an error if the list is incomplete."""
    results = []
    separator = "&" if "?" in endpoint else "?"
    page = 1
    while True:
        batch = gh_json("api", f"{endpoint}{separator}per_page=100&page={page}")
        if not isinstance(batch, list):
            raise ValueError("Expected GitHub list response")
        results.extend(batch)
        if len(batch) < 100:
            return results
        page += 1


def inspect(
    repository: str, *, target: tuple[str, str] | None = None
) -> tuple[BranchDecision, ...]:
    """Read the current branches and PRs without deleting anything.

    Implements cleanup-01.

    Unverifiable generated snapshots remain ineligible. Apply must still use
    the inspected SHA as a deletion lease.
    """
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
        raise ValueError("Expected OWNER/REPO")
    base = f"repos/{repository}"
    metadata = gh_json("api", base)
    if metadata["full_name"] != repository:
        raise ValueError("Repository identity mismatch")
    branches = pages(base + "/branches")
    pulls = pages(base + "/pulls?state=all")
    decisions = cleanup_plan(repository, metadata["default_branch"], branches, pulls, target=target)
    if target is not None:
        return decisions
    return tuple(
        _verify_generated(repository, decision) if decision.snapshot_check is not None else decision
        for decision in decisions
    )


def _verify_generated(repository: str, decision: BranchDecision) -> BranchDecision:
    # Read the file at the checked commit SHA. If it is missing or invalid,
    # do not delete the branch.
    try:
        base = f"repos/{repository}"
        commit = gh_json("api", f"{base}/commits/{decision.sha}")
        if (
            commit["sha"] != decision.sha
            or commit["parents"] != []
            or commit["commit"]["message"] != snapshot_message(decision.name, repository)
        ):
            return decision
        if decision.snapshot_check is SnapshotCheck.DOC:
            # The generated commit message names the repository and PR.
            # The command handler runs without PyYAML. Check the generated manifest
            # without importing the YAML loader.
            payload = gh_json(
                "api", f"{base}/contents/{CURRENT_LAYOUT.manifest_name}?ref={decision.sha}"
            )
            if payload.get("type") == "file" and payload.get("encoding") == "base64":
                return replace(
                    decision, eligible=True, reason="closed PR doc snapshot", snapshot_check=None
                )
            return decision
        payload = gh_json("api", f"{base}/contents/record.json?ref={decision.sha}")
        if payload["encoding"] != "base64":
            return decision
        record = json.loads(base64.b64decode(payload["content"]))
        if record["schema_version"] != 1 or record["repository"] != repository:
            return decision
        if decision.snapshot_check is SnapshotCheck.RUN:
            if run_branch(record["run_id"], record["attempt"]) == decision.name:
                return replace(
                    decision,
                    eligible=True,
                    reason="retired native run snapshot",
                    snapshot_check=None,
                )
        elif (
            decision.snapshot_check is SnapshotCheck.BUILD and record.get("target") == decision.name
        ):
            return replace(
                decision, eligible=True, reason="closed PR build snapshot", snapshot_check=None
            )
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError):
        pass
    return decision


def delete_branch(remote: str, decision: BranchDecision) -> None:
    """Delete the branch only if its SHA still matches the checked SHA.

    Implements cleanup-04.

    Raises:
        ValueError: Ineligible decision.
        subprocess.CalledProcessError: Invalid ref, stale lease or failed push.
    """
    if not decision.eligible:
        raise ValueError("Branch is not eligible")
    ref = "refs/heads/" + decision.name
    subprocess.run(["git", "check-ref-format", ref], check=True, capture_output=True)
    subprocess.run(
        [
            "git",
            "push",
            "--porcelain",
            f"--force-with-lease={ref}:{decision.sha}",
            "--",
            remote,
            ":" + ref,
        ],
        check=True,
        capture_output=True,
        text=True,
    )


class CleanupOperation:
    """Inspect one repository and optionally delete the eligible branches."""

    def __init__(
        self,
        repository: str,
        recorder: RunRecorder,
        *,
        target: tuple[str, str] | None = None,
    ) -> None:
        self.repository = repository
        self.recorder = recorder
        self.target = target

    def run(self, *, apply: bool, setup_git: bool = False) -> dict:
        """Read the current branches again, then preview or apply the decisions.

        Implements cleanup-04.

        A failed deletion is recorded with its error; other eligible branches
        can still be deleted. Git refuses deletion if the branch SHA changed.
        """
        decisions = (
            inspect(self.repository, target=self.target)
            if self.target
            else inspect(self.repository)
        )
        if apply and setup_git:
            subprocess.run(["gh", "auth", "setup-git"], check=True, capture_output=True)
        result = {"branches": [], "errors": []}
        for decision in decisions:
            item = decision.to_report()
            item["status"] = "eligible" if decision.eligible else "kept"
            if apply and decision.eligible:
                try:
                    delete_branch(f"https://github.com/{self.repository}.git", decision)
                    item["status"] = "deleted"
                except (OSError, ValueError, subprocess.CalledProcessError) as exc:
                    item["status"] = "failed"
                    result["errors"].append(f"{decision.name}: {exc}")
            result["branches"].append(item)
            self.recorder.event("branch_decision", **item)
        return result


def cleanup(
    repository: str,
    recorder: RunRecorder,
    *,
    apply: bool,
    target: tuple[str, str] | None = None,
    setup_git: bool = False,
) -> dict:
    """Run a cleanup operation for existing CLI and command callers."""
    return CleanupOperation(repository, recorder, target=target).run(
        apply=apply, setup_git=setup_git
    )


def cleanup_cli(argv: list[str]) -> int:
    """List branches to delete by default; delete only with --apply."""
    parser = argparse.ArgumentParser(
        description=module_purpose(__doc__), prog="python -m ci cleanup"
    )
    parser.add_argument("--repo", required=True, metavar="OWNER/REPO")
    parser.add_argument("--apply", action="store_true", help="Delete eligible remote branches.")
    parser.add_argument(
        "--branch",
        nargs=2,
        metavar=("NAME", "HEAD_SHA"),
        help="Select one reviewed topic branch, even if unmerged.",
    )
    args = parser.parse_args(argv)
    recorder = RunRecorder(Path("build/commands") / ("cleanup-" + uuid4().hex))
    start = perf_counter()
    report = {"repository": args.repo, "apply": args.apply, "branches": [], "errors": []}
    recorder.event("cleanup_started", repository=args.repo, apply=args.apply)
    try:
        target = tuple(args.branch) if args.branch else None
        report.update(cleanup(args.repo, recorder, apply=args.apply, target=target))
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as exc:
        report["errors"].append(str(exc))
    report["duration_s"] = perf_counter() - start
    (recorder.output / "cleanup.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    recorder.event(
        "cleanup_finished", errors=len(report["errors"]), duration_s=report["duration_s"]
    )
    print(json.dumps(report, indent=2))
    return int(bool(report["errors"]))
