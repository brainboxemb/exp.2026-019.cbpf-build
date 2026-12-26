"""
---
kind: implementation
component: cleanup
purpose: >-
  Determine which branches may be removed from supplied branch and PR evidence. Protect active
  source and publication branches; keep deletion and remote API calls outside the policy.
context:
  architecture: ci/docs/architecture/execution.md
  requirements: ci/docs/design/cleanup.yml
---
"""

import re
from dataclasses import dataclass

from ...storage.refs import is_generated_branch


@dataclass(frozen=True)
class BranchDecision:
    """An immutable eligibility decision for an observed SHA, not proof of deletion."""

    name: str
    sha: str
    eligible: bool
    reason: str
    merged_pr: int | None = None


def cleanup_plan(
    repository: str,
    default_branch: str,
    branches: list[dict],
    pulls: list[dict],
    *,
    target: tuple[str, str] | None = None,
) -> tuple[BranchDecision, ...]:
    """Select eligible refs from a complete inventory without side effects.

    Implements commands-02.
    Implements cleanup-02.
    Implements cleanup-03.

    Automatic topic cleanup requires exact merged DEV PR evidence. Closed PR
    snapshots need separate verification. Targeted cleanup may discard unmerged
    topic work only at the requested current SHA.
    """
    if target is not None and not re.fullmatch(r"[0-9a-f]{40}", target[1]):
        raise ValueError("Expected a 40-character branch SHA")

    def local(ref: dict) -> bool:
        return (ref.get("repo") or {}).get("full_name") == repository

    active = {
        ref["ref"]
        for pr in pulls
        if pr["state"] == "open"
        for ref in (pr["head"], pr["base"])
        if local(ref)
    }
    merged = {
        (pr["head"]["ref"], pr["head"]["sha"]): pr["number"]
        for pr in pulls
        if pr["state"] == "closed"
        and pr.get("merged_at")
        and local(pr["head"])
        and local(pr["base"])
        and pr["base"]["ref"] == "dev"
    }
    closed = {
        pr["number"]
        for pr in pulls
        if pr["state"] == "closed" and local(pr["base"]) and local(pr["head"])
    }
    decisions = []
    for branch in sorted(branches, key=lambda b: b["name"]):
        name, sha = branch["name"], branch["commit"]["sha"]
        if target is not None:
            if name != target[0]:
                continue
            if sha != target[1]:
                raise ValueError("Branch revision changed since request")
        pr = merged.get((name, sha))
        if (
            name in {default_branch, "main", "dev", "commands"}
            or branch["protected"]
            or name in active
        ):
            reason = "permanent, protected or open pull request"
        elif (
            target is None
            and (match := re.fullmatch(r"(build|doc)/pr-([1-9][0-9]*)", name))
            and int(match[2]) in closed
        ):
            decisions.append(
                BranchDecision(
                    name, sha, False, f"closed PR {match[1]}; verify snapshot", int(match[2])
                )
            )
            continue
        elif target is not None and name in ("run", "build123"):
            decisions.append(
                BranchDecision(name, sha, True, "explicit retirement of legacy storage")
            )
            continue
        elif is_generated_branch(name):
            reason = "generated storage branch"
        elif target is not None and pr is None:
            decisions.append(
                BranchDecision(name, sha, True, "explicit discard; no exact merged DEV PR")
            )
            continue
        elif pr is None:
            reason = "no merged DEV PR for current head"
        else:
            decisions.append(BranchDecision(name, sha, True, "exact merged DEV PR", pr))
            continue
        decisions.append(BranchDecision(name, sha, False, reason))
    if target is not None:
        if not decisions:
            raise ValueError("Requested branch does not exist")
        if not decisions[0].eligible:
            raise ValueError("Targeted cleanup refused: " + decisions[0].reason)
    return tuple(decisions)
