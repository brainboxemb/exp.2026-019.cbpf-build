"""
---
kind: implementation
component: merge
purpose: >-
  Define permitted same-repository merge routes and their merge methods: topic to DEV uses
  squash, DEV to MAIN uses a merge commit.
context:
  architecture: ci/docs/architecture/execution.md
---
"""


def merge_method(source: str, target: str, *, same_repository: bool = True) -> str:
    """Return the required PR merge method or reject an unsupported route."""
    if target == "dev" and source not in ("main", "dev"):
        return "squash"
    if source == "dev" and target == "main" and same_repository:
        return "merge"
    raise ValueError(f"Unsupported merge route: {source} -> {target}")
