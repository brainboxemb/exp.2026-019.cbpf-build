"""
---
kind: implementation
component: cleanup
purpose: >-
  Decide which branches may be deleted using the supplied branch and PR lists.
  Protect active and permanent branches. Do not call GitHub or delete branches here.
context:
  architecture: ci/docs/architecture/execution.md
  requirements: ci/docs/design/cleanup.yml
---
"""

import re
from dataclasses import dataclass
from enum import Enum, auto

from ...storage.refs import RETIRED_STORAGE_BRANCHES, is_generated_branch, is_run_branch


class SnapshotCheck(Enum):
    """The file and commit checks needed before deleting a generated branch."""

    RUN = auto()
    BUILD = auto()
    DOC = auto()


@dataclass(frozen=True)
class BranchDecision:
    """A decision to keep or delete a branch at a specific commit SHA."""

    name: str
    sha: str
    eligible: bool
    reason: str
    merged_pr: int | None = None
    snapshot_check: SnapshotCheck | None = None

    def to_report(self) -> dict:
        """Return the public branch report without the internal check type."""
        return {
            "name": self.name,
            "sha": self.sha,
            "eligible": self.eligible,
            "reason": self.reason,
            "merged_pr": self.merged_pr,
        }


class BranchInventory:
    """Check branch deletion rules using one repository's branch and PR lists."""

    def __init__(
        self, repository: str, default_branch: str, branches: list[dict], pulls: list[dict]
    ) -> None:
        self.repository = repository
        self.branches = tuple(sorted(branches, key=lambda branch: branch["name"]))
        self.protected = {default_branch, "main", "dev", "commands"}
        self.protected.update(branch["name"] for branch in branches if branch["protected"])
        self.protected.update(
            ref["ref"]
            for pr in pulls
            if pr["state"] == "open"
            for ref in (pr["head"], pr["base"])
            if self._local(ref)
        )
        self.merged = {
            (pr["head"]["ref"], pr["head"]["sha"]): pr["number"]
            for pr in pulls
            if pr["state"] == "closed"
            and pr.get("merged_at")
            and self._local(pr["head"])
            and self._local(pr["base"])
            and pr["base"]["ref"] == "dev"
        }
        self.closed = {
            pr["number"]
            for pr in pulls
            if pr["state"] == "closed" and self._local(pr["base"]) and self._local(pr["head"])
        }

    def _local(self, ref: dict) -> bool:
        return (ref.get("repo") or {}).get("full_name") == self.repository

    def _decide(self, name: str, sha: str, *, targeted: bool) -> BranchDecision:
        if name in self.protected:
            return BranchDecision(name, sha, False, "permanent, protected or open pull request")

        match = re.fullmatch(r"(build|doc)/pr-([1-9][0-9]*)", name)
        if not targeted and match and int(match[2]) in self.closed:
            check = SnapshotCheck.BUILD if match[1] == "build" else SnapshotCheck.DOC
            return BranchDecision(
                name, sha, False, f"closed PR {match[1]}; verify snapshot", int(match[2]), check
            )
        if targeted and name in RETIRED_STORAGE_BRANCHES:
            return BranchDecision(name, sha, True, "explicit retirement of legacy storage")
        if is_generated_branch(name):
            check = SnapshotCheck.RUN if not targeted and is_run_branch(name) else None
            return BranchDecision(
                name, sha, False, "generated storage branch", snapshot_check=check
            )

        pr = self.merged.get((name, sha))
        if pr is not None:
            return BranchDecision(name, sha, True, "exact merged DEV PR", pr)
        if targeted:
            return BranchDecision(name, sha, True, "explicit discard; no exact merged DEV PR")
        return BranchDecision(name, sha, False, "no merged DEV PR for current head")

    def plan(self, *, target: tuple[str, str] | None = None) -> tuple[BranchDecision, ...]:
        """Decide which branches can be deleted without changing Git.

        Implements commands-02.
        Implements cleanup-02.
        Implements cleanup-03.

        A targeted request must name the current commit. An automatic request
        may need to check the files in a generated snapshot before deleting it.
        """
        if target is not None and not re.fullmatch(r"[0-9a-f]{40}", target[1]):
            raise ValueError("Expected a 40-character branch SHA")
        decisions = []
        for branch in self.branches:
            name, sha = branch["name"], branch["commit"]["sha"]
            if target is not None:
                if name != target[0]:
                    continue
                if sha != target[1]:
                    raise ValueError("Branch revision changed since request")
            decisions.append(self._decide(name, sha, targeted=target is not None))
        if target is not None:
            if not decisions:
                raise ValueError("Requested branch does not exist")
            if not decisions[0].eligible:
                raise ValueError("Targeted cleanup refused: " + decisions[0].reason)
        return tuple(decisions)


def cleanup_plan(
    repository: str,
    default_branch: str,
    branches: list[dict],
    pulls: list[dict],
    *,
    target: tuple[str, str] | None = None,
) -> tuple[BranchDecision, ...]:
    """Build the branch inventory and return its decisions."""
    return BranchInventory(repository, default_branch, branches, pulls).plan(target=target)
