"""Inspect GitHub branch/PR evidence and optionally delete with a Git lease."""

import argparse
import json
import re
import subprocess
from dataclasses import asdict
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from .github import gh_json
from ..planning.cleanup import BranchDecision, cleanup_plan
from ..reporting.recorder import RunRecorder


def pages(endpoint: str) -> list[dict]:
    """Fetch every page; a truncated inventory must not authorize deletion."""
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


def inspect(repository: str) -> tuple[BranchDecision, ...]:
    """Read branch and PR snapshots from the explicitly requested repository."""
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
        raise ValueError("Expected OWNER/REPO")
    base = f"repos/{repository}"
    metadata = gh_json("api", base)
    if metadata["full_name"] != repository:
        raise ValueError("Repository identity mismatch")
    return cleanup_plan(repository, metadata["default_branch"], pages(base + "/branches"),
                        pages(base + "/pulls?state=all"))


def delete_branch(remote: str, decision: BranchDecision) -> None:
    """Delete only the inspected ref; Git rejects a concurrently changed head."""
    if not decision.eligible:
        raise ValueError("Branch is not eligible")
    ref = "refs/heads/" + decision.name
    subprocess.run(["git", "check-ref-format", ref], check=True, capture_output=True)
    subprocess.run(["git", "push", "--porcelain",
                    f"--force-with-lease={ref}:{decision.sha}", "--", remote, ":" + ref],
                   check=True, capture_output=True, text=True)


def cleanup_cli(argv: list[str]) -> int:
    """Preview by default. Apply explicitly, with a fresh inventory and logs."""
    parser = argparse.ArgumentParser(description=__doc__, prog="python -m ci cleanup")
    parser.add_argument("--repo", required=True, metavar="OWNER/REPO")
    parser.add_argument("--apply", action="store_true", help="Delete eligible remote branches.")
    args = parser.parse_args(argv)
    recorder = RunRecorder(Path("build/commands") / ("cleanup-" + uuid4().hex))
    start = perf_counter()
    report = {"repository": args.repo, "apply": args.apply, "branches": [], "errors": []}
    recorder.event("cleanup_started", repository=args.repo, apply=args.apply)
    try:
        decisions = inspect(args.repo)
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
    (recorder.output / "cleanup.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    recorder.event("cleanup_finished", errors=len(report["errors"]), duration_s=report["duration_s"])
    print(json.dumps(report, indent=2))
    return int(bool(report["errors"]))
