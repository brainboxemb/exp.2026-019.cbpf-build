"""
---
kind: implementation
component: merge
purpose: >-
  Execute or preview an explicitly requested PR merge. Check the expected head, repository route
  and MAIN candidate checks before allowing a mutation; retain the actual merge result.
  DEV candidate evidence is checked by the remote command caller.
context:
  architecture: ci/docs/architecture/execution.md
---
"""

import argparse
import json
import subprocess
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from ...documentation.header import module_purpose
from ...reporting.recorder import RunRecorder
from ..github import gh_json
from .policy import merge_method


def merge_pr(
    repository: str,
    number: int,
    recorder: RunRecorder,
    *,
    dry_run: bool,
    expected_head: str | None = None,
) -> dict:
    """Preview or apply a merge guarded by the inspected head SHA.

    DEV candidate verification belongs to the caller. MAIN requires the
    successful CI / Build and test check here. This function does not dispatch CI.

    Returns:
        Decision including the merge SHA on successful apply.
    """
    pr = gh_json(
        "pr",
        "view",
        str(number),
        "--repo",
        repository,
        "--json",
        "number,headRefName,baseRefName,headRefOid,isCrossRepository,state,isDraft,mergeable,statusCheckRollup",
    )
    method = merge_method(
        pr["headRefName"], pr["baseRefName"], same_repository=not pr["isCrossRepository"]
    )
    if (
        pr["number"] != number
        or pr["state"] != "OPEN"
        or pr["isDraft"]
        or pr["mergeable"] != "MERGEABLE"
    ):
        raise ValueError("PR must be open, ready and mergeable.")
    if expected_head is not None and pr["headRefOid"] != expected_head:
        raise ValueError("PR head changed since request")
    checks = [
        c
        for c in pr["statusCheckRollup"]
        if c.get("name") == "Build and test" and c.get("workflowName") == "CI"
    ]
    if pr["baseRefName"] == "main" and (
        not checks
        or any(c.get("status") != "COMPLETED" or c.get("conclusion") != "SUCCESS" for c in checks)
    ):
        raise ValueError("CI / Build and test must be successful.")
    decision = {
        "number": number,
        "method": method,
        "head_sha": pr["headRefOid"],
        "target": pr["baseRefName"],
    }
    recorder.event("merge_planned", **decision)
    if dry_run:
        return decision
    response = gh_json(
        "api",
        "--method",
        "PUT",
        f"repos/{repository}/pulls/{number}/merge",
        "-f",
        f"sha={decision['head_sha']}",
        "-f",
        f"merge_method={method}",
    )
    if response.get("merged") is not True:
        raise ValueError(response.get("message", "GitHub refused the merge."))
    return {**decision, "merge_sha": response["sha"]}


def merge_cli(argv: list[str]) -> int:
    """Merge a named PR only when explicitly requested; retain local evidence."""
    parser = argparse.ArgumentParser(description=module_purpose(__doc__), prog="python -m ci merge")
    parser.add_argument("number", type=int)
    parser.add_argument("--repo", required=True, metavar="OWNER/REPO")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    if args.number < 1:
        parser.error("PR number must be positive.")
    recorder = RunRecorder(Path("build/commands") / ("merge-" + uuid4().hex))
    start = perf_counter()
    evidence = {"repository": args.repo, "number": args.number, "dry_run": args.dry_run}
    recorder.event("merge_requested", **evidence)
    try:
        evidence.update(merge_pr(args.repo, args.number, recorder, dry_run=args.dry_run))
        evidence["status"] = "planned" if args.dry_run else "merged"
    except (ValueError, KeyError, OSError, subprocess.CalledProcessError) as exc:
        evidence.update(status="failed", error=str(exc))
    evidence["duration_s"] = perf_counter() - start
    (recorder.output / "merge.json").write_text(
        json.dumps(evidence, indent=2) + "\n", encoding="utf-8"
    )
    recorder.event("merge_finished", **evidence)
    print(json.dumps(evidence, indent=2))
    return int(evidence["status"] == "failed")
