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
from dataclasses import asdict, dataclass
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from ...documentation.header import module_purpose
from ...reporting.recorder import RunRecorder
from ..github import gh_json
from .policy import merge_method


@dataclass(frozen=True)
class MergePlan:
    """The PR and exact commit that passed the merge checks."""

    number: int
    method: str
    head_sha: str
    target: str


class MergeOperation:
    """Check or merge one PR in the requested repository."""

    def __init__(
        self,
        repository: str,
        number: int,
        recorder: RunRecorder,
        *,
        expected_head: str | None = None,
    ) -> None:
        self.repository = repository
        self.number = number
        self.recorder = recorder
        self.expected_head = expected_head

    def _verify_dev_build(self, head: str) -> None:
        """Check that the stored PR build matches the current head and passed."""
        branch = f"build/pr-{self.number}"
        response = gh_json(
            "api", f"repos/{self.repository}/contents/record.json?ref=build%2Fpr-{self.number}"
        )
        record = json.loads(base64.b64decode(response["content"]))
        build = record.get("build") or {}
        if (
            record.get("repository") != self.repository
            or record.get("target") != branch
            or record.get("requested_pr") != self.number
            or record.get("head_sha") != head
            or record.get("conclusion") != "success"
            or record.get("build_evidence") != "verified"
            or record.get("output_evidence") != "verified"
            or build.get("revision") != head
            or build.get("exit_code") != 0
        ):
            raise ValueError("Current PR head has no successful verified build; run its CI job")

    @staticmethod
    def _verify_main_check(pr: dict) -> None:
        """Require a successful CI / Build and test check for promotion to MAIN."""
        checks = [
            check
            for check in pr["statusCheckRollup"]
            if check.get("name") == "Build and test" and check.get("workflowName") == "CI"
        ]
        if not checks or any(
            check.get("status") != "COMPLETED" or check.get("conclusion") != "SUCCESS"
            for check in checks
        ):
            raise ValueError("CI / Build and test must be successful.")

    def check(self) -> MergePlan:
        """Read the current PR and check its route, head and required build.

        Implements merge-01.

        This does not merge or start a build. A DEV PR needs a successful
        stored job for its current head; a MAIN PR needs the native check.
        """
        pr = gh_json(
            "pr",
            "view",
            str(self.number),
            "--repo",
            self.repository,
            "--json",
            "number,headRefName,baseRefName,headRefOid,isCrossRepository,state,isDraft,mergeable,statusCheckRollup",
        )
        method = merge_method(
            pr["headRefName"], pr["baseRefName"], same_repository=not pr["isCrossRepository"]
        )
        if (
            pr["number"] != self.number
            or pr["state"] != "OPEN"
            or pr["isDraft"]
            or pr["mergeable"] != "MERGEABLE"
        ):
            raise ValueError("PR must be open, ready and mergeable.")
        head = pr["headRefOid"]
        if self.expected_head is not None and head != self.expected_head:
            raise ValueError("PR head changed since request")
        target = pr["baseRefName"]
        if target == "dev":
            self._verify_dev_build(head)
        else:
            self._verify_main_check(pr)
        return MergePlan(self.number, method, head, target)

    def run(self, *, dry_run: bool) -> dict:
        """Check again on every call; merge only the commit just checked.

        Implements merge-01.

        Return the checked PR, target, method and head SHA. On apply, also
        return the new merge SHA. GitHub refuses a merge if the head changed.
        """
        plan = self.check()
        decision = asdict(plan)
        self.recorder.event("merge_planned", **decision)
        if dry_run:
            return decision
        response = gh_json(
            "api",
            "--method",
            "PUT",
            f"repos/{self.repository}/pulls/{plan.number}/merge",
            "-f",
            f"sha={plan.head_sha}",
            "-f",
            f"merge_method={plan.method}",
        )
        if response.get("merged") is not True:
            raise ValueError(response.get("message", "GitHub refused the merge."))
        return {**decision, "merge_sha": response["sha"]}


def merge_pr(
    repository: str,
    number: int,
    recorder: RunRecorder,
    *,
    dry_run: bool,
    expected_head: str | None = None,
) -> dict:
    """Run a merge operation for existing CLI and command callers."""
    operation = MergeOperation(repository, number, recorder, expected_head=expected_head)
    return operation.run(dry_run=dry_run)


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
