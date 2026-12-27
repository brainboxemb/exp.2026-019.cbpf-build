"""
---
kind: implementation
component: merge
purpose: >-
  Check whether a pull request can be merged, then merge it if requested.
  The local CLI and /ci merge use the same checks.
context:
  architecture: ci/docs/architecture/execution.md
  requirements: ci/docs/design/merge.yml
---
"""

import argparse
import base64
import json
import subprocess
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from ...documentation.header import module_purpose
from ...reporting.recorder import RunRecorder
from ..github import gh_json
from .policy import merge_method


def verify_dev_evidence(repository: str, number: int, head: str) -> None:
    """Check record.json on build/pr-N for a successful build of the current PR head.

    Implements merge-01.

    This checks the selected job; it does not require the standard PR job.
    """
    response = gh_json("api", f"repos/{repository}/contents/record.json?ref=build%2Fpr-{number}")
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


def merge_pr(
    repository: str,
    number: int,
    recorder: RunRecorder,
    *,
    dry_run: bool,
    expected_head: str | None = None,
) -> dict:
    """Check the PR and optionally merge the exact commit that passed the checks.

    Implements merge-01.

    A PR to DEV needs a successful stored build for its current head.
    A PR to MAIN needs the successful CI / Build and test check in GitHub.
    This function does not start a build.

    Returns:
        PR number, target, merge method and checked head SHA. Also the new merge SHA if merged.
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
    if pr["baseRefName"] == "dev":
        verify_dev_evidence(repository, number, pr["headRefOid"])
    else:
        checks = [
            c
            for c in pr["statusCheckRollup"]
            if c.get("name") == "Build and test" and c.get("workflowName") == "CI"
        ]
        if not checks or any(
            c.get("status") != "COMPLETED" or c.get("conclusion") != "SUCCESS" for c in checks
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
    """Handle the local merge command and write its result to merge.json."""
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
