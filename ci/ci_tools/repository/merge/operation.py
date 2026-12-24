"""
---
kind: implementation
component: merge
purpose: >-
  Execute or preview an explicitly requested PR merge. Check the expected head, repository route
  and MAIN candidate status checks before allowing a mutation. DEV candidate verification belongs
  to the caller; retain the actual merge result.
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
    """Preview or apply the permitted merge of an open, ready PR.

    Args:
        repository: GitHub owner/repository identifier.
        number: Pull request number.
        recorder: Event recorder for the current command.
        dry_run: Return the decision without invoking the merge endpoint.
        expected_head: Optional exact head SHA supplied by the caller.

    Returns:
        Decision with PR number, merge method, inspected head SHA and target
        branch. On apply, also include the resulting merge commit SHA.

    Raises:
        ValueError: Unsupported route, stale head, unavailable mergeability,
            draft or closed PR, missing or unsuccessful MAIN build check,
            or GitHub refusing the merge.
        KeyError: Required response fields are absent.
        OSError: GitHub CLI cannot be started.
        subprocess.CalledProcessError: A GitHub request fails.

    For DEV, the caller verifies the exact candidate before requesting a merge.
    For MAIN, this function also requires successful CI / Build and test checks.
    Apply binds the merge to the inspected PR head through GitHub's SHA guard.
    This function does not dispatch subsequent verification or publish products.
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
    """Translate merge CLI arguments into an audited preview or apply request.

    Args:
        argv: Arguments following the merge subcommand.

    Returns:
        0 for a planned or completed merge, 1 for a recorded operation failure.

    The default is apply; --dry-run is required to preview. A fresh command
    directory contains merge.json and the event log. Argument parsing and
    evidence-initialization failures can terminate before that report exists.
    """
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
