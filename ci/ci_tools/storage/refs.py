"""
---
kind: implementation
component: storage
purpose: >-
  Define the Git branch names used for generated build results and navigation indexes.
  These branches are not source branches.
context:
  architecture: ci/docs/architecture/publication.md
---
"""

import re

# These obsolete generated refs can only be removed by an explicit exact-SHA request.
RETIRED_STORAGE_BRANCHES = frozenset({"run", "build123"})
GENERATED_BRANCHES = RETIRED_STORAGE_BRANCHES | frozenset(
    {"build", "gh-pages", "doc/main", "doc/dev", "build/main", "build/dev"}
)


def run_branch(run: int, attempt: int) -> str:
    """Return the branch name for a positive run and attempt number."""
    if any(type(n) is not int or n < 1 for n in (run, attempt)):
        raise ValueError("Invalid run identity")
    return f"runs/{run}-{attempt}"


def is_run_branch(branch: str) -> bool:
    """Check whether the name matches runs/<run>-<attempt>."""
    return re.fullmatch(r"runs/[1-9][0-9]*-[1-9][0-9]*", branch) is not None


def is_build_branch(branch: str) -> bool:
    """Check for build/main, build/dev or build/pr-N."""
    return (
        branch in ("build/main", "build/dev")
        or re.fullmatch(r"build/pr-[1-9][0-9]*", branch) is not None
    )


def is_doc_branch(branch: str) -> bool:
    """Check for doc/main, doc/dev or doc/pr-N."""
    return (
        branch in ("doc/main", "doc/dev") or re.fullmatch(r"doc/pr-[1-9][0-9]*", branch) is not None
    )


def snapshot_message(branch: str, repository: str | None = None) -> str:
    """Write a commit message that names the branch and, for PR docs, the repository."""
    message = f"Update {branch} snapshot"
    if re.fullmatch(r"doc/pr-[1-9][0-9]*", branch):
        if not repository or not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
            raise ValueError("Missing PR documentation repository")
        message += f"\n\nRepository: {repository}"
    return message


def is_generated_branch(branch: str) -> bool:
    """Check whether a branch name is reserved for generated files."""
    return (
        branch in GENERATED_BRANCHES
        or is_run_branch(branch)
        or is_build_branch(branch)
        or is_doc_branch(branch)
    )
