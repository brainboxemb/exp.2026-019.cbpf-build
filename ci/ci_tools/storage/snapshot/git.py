"""
---
kind: implementation
component: snapshot
purpose: >-
  Save generated files to Git branches with one parentless commit per update.
  Use a Git push lease to avoid overwriting a concurrent update. Export website files when requested.
context:
  architecture: ci/docs/architecture/publication.md
---
"""

import re
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory

from ..refs import is_build_branch, is_doc_branch, snapshot_message


def _git(root: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=root, check=True, capture_output=True, text=True
    ).stdout.strip()


def _checkout(root: Path, remote: str, ref: str) -> str:
    """Fetch the target branch at depth one, or return no SHA if it does not exist."""
    _git(root, "init", "--quiet")
    listing = _git(root, "ls-remote", "--refs", "--", remote, ref)
    if not listing:
        return ""
    expected, actual_ref = listing.split()
    if actual_ref != ref or not re.fullmatch(r"[0-9a-f]{40}", expected):
        raise ValueError("Unexpected snapshot ref")
    _git(root, "fetch", "--depth=1", "--no-tags", "--", remote, ref)
    if _git(root, "rev-parse", "FETCH_HEAD") != expected:
        raise ValueError("Snapshot moved during fetch")
    _git(root, "checkout", "--detach", expected)
    return expected


def _export(root: Path, destination: Path) -> None:
    """Copy tracked regular files, excluding .git and symlinks."""
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    destination.mkdir(parents=True)
    names = (
        subprocess.check_output(["git", "ls-files", "-z"], cwd=root).decode("utf-8").split(chr(0))
    )
    for name in filter(None, names):
        path = PurePosixPath(name)
        if path.is_absolute() or any(
            p in (".", "..") or p.casefold() == ".git" for p in path.parts
        ):
            raise ValueError("Unsafe snapshot export path")
        source = root
        for part in path.parts:
            source = source / part
            if source.is_symlink():
                raise ValueError("Symlink in snapshot export")
        if not source.is_file():
            raise ValueError("Snapshot export requires regular files")
        target = destination / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)


def export_pages(remote: str, destination: Path) -> str:
    """Copy the files already stored on gh-pages without downloading build artifacts."""
    with TemporaryDirectory(prefix="ci-snapshot-") as directory:
        root = Path(directory)
        revision = _checkout(root, remote, "refs/heads/gh-pages")
        if not revision:
            raise ValueError("No existing Pages snapshot")
        _export(root, destination)
        return revision


def update_snapshot(
    remote: str,
    branch: str,
    mutate: Callable[[Path], None],
    *,
    verify: Callable[[], None] | None = None,
    export_to: Path | None = None,
    repository: str | None = None,
) -> str:
    """Check out the target branch, change its files and push a parentless commit.

    Implements hosted-publication-08.

    The push uses --force-with-lease with the original branch SHA. If another
    process changes the branch, the push fails; read the branch again before retrying.
    The caller checks permission and source commit. Run the optional verify callback
    just before the push. Export from the same checkout if requested; do not deploy.
    """
    if not is_build_branch(branch) and not is_doc_branch(branch) and branch != "gh-pages":
        raise ValueError(f"Not a generated branch: {branch}")
    message = snapshot_message(branch, repository)
    ref = f"refs/heads/{branch}"
    with TemporaryDirectory(prefix="ci-snapshot-") as directory:
        root = Path(directory)
        expected = _checkout(root, remote, ref)
        _git(root, "config", "user.name", "CI snapshot")
        _git(root, "config", "user.email", "ci-snapshot@users.noreply.github.com")
        mutate(root)
        _git(root, "add", "--force", "--all", "--", ".")
        tree = _git(root, "write-tree")
        unchanged = (
            is_build_branch(branch) and expected and tree == _git(root, "rev-parse", "HEAD^{tree}")
        )
        if export_to is not None:
            # If copying files for Pages fails, leave the remote branch unchanged.
            _export(root, export_to)
        if verify is not None:
            verify()
        if unchanged:
            if _git(root, "ls-remote", "--refs", "--", remote, ref) != f"{expected}\t{ref}":
                raise subprocess.CalledProcessError(1, ["git", "ls-remote", ref])
            return expected
        commit = _git(root, "commit-tree", tree, "-m", message)
        _git(
            root,
            "push",
            "--porcelain",
            f"--force-with-lease={ref}:{expected}",
            "--",
            remote,
            f"{commit}:{ref}",
        )
        return commit
