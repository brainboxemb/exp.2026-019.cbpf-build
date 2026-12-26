"""
---
kind: implementation
component: merge
purpose: >-
  Select the merge method for an allowed same-repository branch route.
context:
  architecture: ci/docs/architecture/execution.md
---
"""


def merge_method(source: str, target: str, *, same_repository: bool = True) -> str:
    """Return squash for topic to DEV, merge for same-repository DEV to MAIN.

    Raises:
        ValueError: Unsupported branch route.
    """
    if same_repository and target == "dev" and source not in ("main", "dev"):
        return "squash"
    if source == "dev" and target == "main" and same_repository:
        return "merge"
    raise ValueError(f"Unsupported merge route: {source} -> {target}")
