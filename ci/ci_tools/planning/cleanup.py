"""Select only branches whose current head was actually merged into DEV.

---
kind: implementation
component: cleanup
purpose: "Select only branches whose current head was actually merged into DEV."
context:
  architecture: ci/docs/architecture/execution.md
  requirements: ci/docs/requirements/cleanup.yml
---
"""

from dataclasses import dataclass

from .storage import is_generated_branch


@dataclass(frozen=True)
class BranchDecision:
    """A branch snapshot and the reason it is kept or eligible."""
    name: str
    sha: str
    eligible: bool
    reason: str
    merged_pr: int | None = None


def cleanup_plan(repository: str, default_branch: str, branches: list[dict],
                 pulls: list[dict]) -> tuple[BranchDecision, ...]:
    """Use exact PR head evidence, not Git ancestry (squash changes ancestry).

    Keep permanent/protected branches, open PR sources and targets, and
    branches without an exact same-repository merged PR to DEV.
    """
    def local(ref: dict) -> bool:
        return (ref.get("repo") or {}).get("full_name") == repository

    active = {ref["ref"] for pr in pulls if pr["state"] == "open"
              for ref in (pr["head"], pr["base"]) if local(ref)}
    merged = {(pr["head"]["ref"], pr["head"]["sha"]): pr["number"]
              for pr in pulls if pr["state"] == "closed" and pr.get("merged_at")
              and local(pr["head"]) and local(pr["base"]) and pr["base"]["ref"] == "dev"}
    decisions = []
    for branch in sorted(branches, key=lambda b: b["name"]):
        name, sha = branch["name"], branch["commit"]["sha"]
        pr = merged.get((name, sha))
        if is_generated_branch(name):
            reason = "generated storage branch"
        elif name in {"main", "dev", "commands", default_branch} or branch["protected"]:
            reason = "permanent or protected"
        elif name in active:
            reason = "open pull request"
        elif pr is None:
            reason = "no merged DEV PR for current head"
        else:
            decisions.append(BranchDecision(name, sha, True, "exact merged DEV PR", pr))
            continue
        decisions.append(BranchDecision(name, sha, False, reason))
    return tuple(decisions)
