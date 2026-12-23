"""Repository merge route policy.

---
kind: implementation
component: policy
purpose: "Repository merge route policy."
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
