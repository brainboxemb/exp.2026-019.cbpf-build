"""
---
kind: implementation
component: merge
purpose: >-
  Select the merge method for a branch route. Topic to DEV uses squash; same-repository
  DEV to MAIN uses a merge commit. Authentication and candidate checks belong to callers.
context:
  architecture: ci/docs/architecture/execution.md
---
"""


def merge_method(source: str, target: str, *, same_repository: bool = True) -> str:
    """Select a merge method without reading GitHub or changing branches.

    Args:
        source: Source branch name.
        target: Target branch name.
        same_repository: Whether head and base belong to the same repository.

    Returns:
        "squash" for a topic to DEV, "merge" for same-repository DEV to MAIN.

    Raises:
        ValueError: Any other branch route, including a cross-repository
            promotion to MAIN.

    This route policy does not itself authenticate topic PRs to DEV. The
    remote job dispatcher separately restricts its PR builds to the same
    repository.
    """
    if target == "dev" and source not in ("main", "dev"):
        return "squash"
    if source == "dev" and target == "main" and same_repository:
        return "merge"
    raise ValueError(f"Unsupported merge route: {source} -> {target}")
