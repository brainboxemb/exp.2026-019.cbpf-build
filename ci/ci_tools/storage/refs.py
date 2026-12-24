"""
---
kind: implementation
component: storage
purpose: >-
  Identify generated run, build and documentation refs and their snapshot ownership markers.
  Keep generated refs distinct from source development targets.
context:
  architecture: ci/docs/architecture/publication.md
---
"""

import re

GENERATED_BRANCHES = frozenset(
    {"build", "build123", "run", "gh-pages", "doc/main", "doc/dev", "build/main", "build/dev"}
)


def run_branch(run: int, attempt: int) -> str:
    """Identify one positive native run and attempt without a shared ref."""
    if any(type(n) is not int or n < 1 for n in (run, attempt)):
        raise ValueError("Invalid run identity")
    return f"runs/{run}-{attempt}"


def is_run_branch(branch: str) -> bool:
    """Recognize only the reserved native attempt namespace."""
    return re.fullmatch(r"runs/[1-9][0-9]*-[1-9][0-9]*", branch) is not None


def is_build_branch(branch: str) -> bool:
    """Identify one permanent or PR build output target."""
    return (
        branch in ("build/main", "build/dev")
        or re.fullmatch(r"build/pr-[1-9][0-9]*", branch) is not None
    )


def is_doc_branch(branch: str) -> bool:
    """Identify a permanent or PR navigation snapshot."""
    return (
        branch in ("doc/main", "doc/dev") or re.fullmatch(r"doc/pr-[1-9][0-9]*", branch) is not None
    )


def snapshot_message(branch: str, repository: str | None = None) -> str:
    """Identify generated PR documentation without adding another metadata file."""
    message = f"Update {branch} snapshot"
    if re.fullmatch(r"doc/pr-[1-9][0-9]*", branch):
        if not repository or not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
            raise ValueError("Missing PR documentation repository")
        message += f"\n\nRepository: {repository}"
    return message


def is_generated_branch(branch: str) -> bool:
    """Reserve current generated refs and the legacy shared run ref."""
    return (
        branch in GENERATED_BRANCHES
        or is_run_branch(branch)
        or is_build_branch(branch)
        or is_doc_branch(branch)
    )
