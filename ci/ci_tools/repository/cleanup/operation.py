"""
---
kind: implementation
component: cleanup
purpose: >-
  Inspect GitHub branch and PR evidence for automatic or explicitly requested cleanup. Verify
  generated targets and delete eligible branches only on apply, guarded by their exact Git
  leases.
context:
  architecture: ci/docs/architecture/execution.md
  requirements: ci/docs/requirements/cleanup.yml
---
"""

import argparse
import base64
import json
import re
import subprocess
from dataclasses import asdict
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from ...documentation.header import module_purpose
from ...reporting.recorder import RunRecorder
from ...storage.refs import is_run_branch, run_branch, snapshot_message
from ..github import gh_json
from .policy import BranchDecision, cleanup_plan


def pages(endpoint: str) -> list[dict]:
    """Retrieve a complete paginated GitHub list before making decisions.

    Args:
        endpoint: GitHub API endpoint, optionally with existing query parameters.

    Returns:
        All records in API order, ending when a page has fewer than 100 items.

    Raises:
        ValueError: A response is not a list.
        subprocess.CalledProcessError: A page request fails.

    Never return a partially retrieved inventory after a failed page.
    """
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
    """Inspect a repository and produce cleanup decisions without deleting refs.

    Implements cleanup-01.

    Args:
        repository: Exact owner/repository identity.
        target: Optional (branch name, expected SHA) for explicit cleanup.

    Returns:
        Decisions from the complete branch and PR inventory. For automatic
        cleanup, additionally verify eligible generated snapshot candidates
        against immutable commit identity and retained metadata.

    Raises:
        ValueError: Invalid repository identity, invalid inventory response,
            or a refused explicit target.
        KeyError: Required GitHub fields are absent.
        subprocess.CalledProcessError: An inventory request fails.

    Unverifiable generated snapshots remain ineligible. A later apply must
    still guard deletion against the inspected SHA.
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
    protected = {b["name"] for b in branches if b["protected"]}
    active = {
        ref["ref"]
        for p in pulls
        if p["state"] == "open"
        for ref in (p["head"], p["base"])
        if (ref.get("repo") or {}).get("full_name") == repository
    }
    return tuple(
        _verify_generated(repository, d)
        if (
            is_run_branch(d.name)
            or d.reason in ("closed PR build; verify snapshot", "closed PR doc; verify snapshot")
        )
        and d.name not in protected | active | {metadata["default_branch"]}
        else d
        for d in decisions
    )


def _verify_generated(repository: str, decision: BranchDecision) -> BranchDecision:
    # Read only this immutable observed revision; malformed or unavailable
    # evidence must never authorize deletion.
    try:
        base = f"repos/{repository}"
        commit = gh_json("api", f"{base}/commits/{decision.sha}")
        if (
            commit["sha"] != decision.sha
            or commit["parents"] != []
            or commit["commit"]["message"] != snapshot_message(decision.name, repository)
        ):
            return decision
        if decision.reason == "closed PR doc; verify snapshot":
            # The parentless commit includes the exact repository and PR target.
            # Check its generated root manifest without loading a YAML dependency
            # in the authenticated command handler.
            payload = gh_json("api", f"{base}/contents/_manifest.yml?ref={decision.sha}")
            if payload.get("type") == "file" and payload.get("encoding") == "base64":
                return BranchDecision(
                    decision.name, decision.sha, True, "closed PR doc snapshot", decision.merged_pr
                )
            return decision
        payload = gh_json("api", f"{base}/contents/record.json?ref={decision.sha}")
        if payload["encoding"] != "base64":
            return decision
        record = json.loads(base64.b64decode(payload["content"]))
        if record["schema_version"] != 1 or record["repository"] != repository:
            return decision
        if is_run_branch(decision.name):
            if run_branch(record["run_id"], record["attempt"]) == decision.name:
                return BranchDecision(
                    decision.name, decision.sha, True, "retired native run snapshot"
                )
        elif (
            record.get("target") == decision.name
            and decision.reason == "closed PR build; verify snapshot"
        ):
            return BranchDecision(
                decision.name, decision.sha, True, "closed PR build snapshot", decision.merged_pr
            )
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError):
        pass
    return decision


def delete_branch(remote: str, decision: BranchDecision) -> None:
    """Delete one explicitly eligible remote branch at its inspected SHA.

    Implements cleanup-04.

    Args:
        remote: Git remote URL supplied by the repository operation.
        decision: Prior eligibility decision with branch name and exact SHA.

    Raises:
        ValueError: The decision is not eligible.
        OSError: Git cannot be started.
        subprocess.CalledProcessError: Invalid ref, failed push or stale lease.

    Validate the full ref and use a force-with-lease deletion tied to that SHA.
    A concurrently advanced branch is not deleted. This function does not
    recompute eligibility or retrieve a new inventory.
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


def cleanup_cli(argv: list[str]) -> int:
    """Run local cleanup with preview as the default operation.

    Args:
        argv: Arguments following the cleanup subcommand.

    Returns:
        0 when no errors were recorded, 1 when inspection or deletion failed.

    --apply enables deletion after a fresh inspection. --branch selects one
    exact reviewed ref rather than automatic candidates. Record each decision
    and actual deletion outcome in cleanup.json and the invocation event log.
    An individual deletion failure does not authorize deleting a different SHA.
    """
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
        decisions = (
            inspect(args.repo, target=tuple(args.branch)) if args.branch else inspect(args.repo)
        )
        for decision in decisions:
            item = {**asdict(decision), "status": "eligible" if decision.eligible else "kept"}
            report["branches"].append(item)
            if args.apply and decision.eligible:
                try:
                    delete_branch(f"https://github.com/{args.repo}.git", decision)
                    item["status"] = "deleted"
                except (OSError, ValueError, subprocess.CalledProcessError) as exc:
                    item["status"] = "failed"
                    report["errors"].append(f"{decision.name}: {exc}")
            recorder.event("branch_decision", **item)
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
