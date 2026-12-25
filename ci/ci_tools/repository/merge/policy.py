"""
---
kind: implementation
component: merge
purpose: >-
  Select the merge method for a branch route. Authentication and candidate checks
  belong to callers.
context:
  architecture: ci/docs/architecture/execution.md
---
"""


def merge_method(source: str, target: str, *, same_repository: bool = True) -> str:
    """Return squash for topic to DEV, merge for same-repository DEV to MAIN.

    Raises:
        ValueError: Unsupported branch route.
    """
    if target == "dev" and source not in ("main", "dev"):
        return "squash"
    if source == "dev" and target == "main" and same_repository:
        return "merge"
    raise ValueError(f"Unsupported merge route: {source} -> {target}")
