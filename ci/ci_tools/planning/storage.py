"""Generated snapshot refs are never development targets.

---
kind: implementation
component: storage
purpose: "Generated snapshot refs are never development targets."
context:
  architecture: ci/docs/architecture/publication.md
---
"""

GENERATED_BRANCHES = frozenset({"build", "run", "gh-pages", "doc/main", "doc/dev"})


import re


def run_branch(run: int, attempt: int) -> str:
    """Identify one positive native run and attempt without a shared ref."""
    if any(type(n) is not int or n < 1 for n in (run, attempt)):
        raise ValueError("Invalid run identity")
    return f"runs/{run}-{attempt}"


def is_run_branch(branch: str) -> bool:
    """Recognize only the reserved native attempt namespace."""
    return re.fullmatch(r"runs/[1-9][0-9]*-[1-9][0-9]*", branch) is not None


def is_generated_branch(branch: str) -> bool:
    """Reserve current generated refs and the legacy shared run ref."""
    return branch in GENERATED_BRANCHES or is_run_branch(branch)
