"""Read the actual PR candidate's changed paths with native Git.

---
kind: implementation
component: changes
purpose: "Read the actual PR candidate's changed paths with native Git."
context:
  architecture: ci/docs/architecture/execution.md
---
"""

import os
import subprocess
from collections.abc import Mapping
from pathlib import Path

from ..model import BuildRequest, Scope


def select_request(root: Path, revision: str, env: Mapping[str, str]) -> tuple[BuildRequest, dict[str, str]]:
    """Select changed work only for a verified DEV PR merge checkout.

    All other events use a full build. Missing or inconsistent Git evidence
    also uses a full build, never an empty affected set.
    """
    full = BuildRequest(Scope.ALL)
    if env.get("GITHUB_EVENT_NAME") != "pull_request" or env.get("GITHUB_BASE_REF") != "dev":
        return full, {"selection_reason": "full build outside DEV pull requests"}

    base = env.get("PR_BASE_SHA", "")
    source = env.get("PR_HEAD_SHA", "")
    if not base or not source or revision != env.get("GITHUB_SHA"):
        return full, {"selection_reason": "missing or inconsistent PR revision evidence"}

    def git(*args: str) -> bytes:
        return subprocess.check_output(["git", *args], cwd=root, stderr=subprocess.PIPE)

    try:
        # Verify the exact candidate parents before trusting its changed paths.
        if git("show", "-s", "--format=%P", "HEAD").decode("ascii").split() != [base, source]:
            return full, {"selection_reason": "candidate parents differ from event"}
        # Disable rename detection so moves across module boundaries include
        # both the removed and the added path. NUL separates unusual filenames.
        raw = git("diff", "--name-only", "--no-renames", "-z", base, "HEAD")
    except (OSError, subprocess.CalledProcessError, UnicodeError):
        return full, {"selection_reason": "Git comparison unavailable"}

    paths = tuple(os.fsdecode(path) for path in raw.split(b"\0") if path)
    return BuildRequest(Scope.CHANGED, paths), {
        "selection_reason": "verified DEV PR candidate diff",
        "comparison_base": base,
        "comparison_head": revision,
        "pr_head": source,
    }
