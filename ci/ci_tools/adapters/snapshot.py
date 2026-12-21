"""Update generated storage without accumulating reachable Git history."""

import re
import subprocess
from collections.abc import Callable
from pathlib import Path
from tempfile import TemporaryDirectory

from ..planning.storage import GENERATED_BRANCHES


def _git(root: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=root, check=True, capture_output=True, text=True
    ).stdout.strip()


def update_snapshot(remote: str, branch: str,
                    mutate: Callable[[Path], None]) -> str:
    """Load current tree, apply trusted mutation and push a parentless commit.

    A ref lease protects first publication and concurrent updates. On failure
    reload and revalidate the producer before retrying. Authentication and
    source validation belong to the trusted caller. No builds or deployment.
    """
    if branch not in GENERATED_BRANCHES:
        raise ValueError(f"Not a generated branch: {branch}")
    ref = f"refs/heads/{branch}"
    with TemporaryDirectory(prefix="ci-snapshot-") as directory:
        root = Path(directory)
        _git(root, "init", "--quiet")
        _git(root, "config", "user.name", "CI snapshot")
        _git(root, "config", "user.email", "ci-snapshot@users.noreply.github.com")
        listing = _git(root, "ls-remote", "--refs", "--", remote, ref)
        expected = ""
        if listing:
            expected, actual_ref = listing.split()
            if actual_ref != ref or not re.fullmatch(r"[0-9a-f]{40}", expected):
                raise ValueError("Unexpected snapshot ref")
            _git(root, "fetch", "--depth=1", "--no-tags", "--", remote, ref)
            if _git(root, "rev-parse", "FETCH_HEAD") != expected:
                raise ValueError("Snapshot moved during fetch")
            _git(root, "checkout", "--detach", expected)
        mutate(root)
        _git(root, "add", "--force", "--all", "--", ".")
        tree = _git(root, "write-tree")
        commit = _git(root, "commit-tree", tree, "-m", f"Update {branch} snapshot")
        _git(root, "push", "--porcelain", f"--force-with-lease={ref}:{expected}",
             "--", remote, f"{commit}:{ref}")
        return commit
