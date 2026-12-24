"""Assemble the Pages snapshot and its overview.

---
kind: implementation
component: publication
purpose: "Assemble the Pages snapshot and its overview."
context:
  architecture: ci/docs/architecture/publication.md
---
"""

import html
import re
import shutil
from pathlib import Path, PurePosixPath

from ...storage.artifacts import fingerprint
from ...storage.snapshot.metadata import producer_order, read_snapshot_json
from .policy import Publication


def _directory(root: Path, relative: str) -> Path:
    """Never traverse an existing symlink inside a generated snapshot."""
    path = root
    for part in PurePosixPath(relative).parts:
        path = path / part
        if path.is_symlink() or (path.exists() and not path.is_dir()):
            raise ValueError("Unsafe snapshot destination")
    return path


def _replace(destination: Path, staged: Path, manifest: dict) -> None:
    """Replace one directory; never replace newer output with an older run."""
    if destination.exists():
        existing = read_snapshot_json(destination / "manifest.json")
        if producer_order(existing) > producer_order(manifest):
            raise ValueError("Cannot replace a newer snapshot")
        shutil.rmtree(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(staged, destination)


def _assert_public(staged: Path, request: Publication) -> dict:
    manifest = read_snapshot_json(staged / "manifest.json")
    if (
        manifest["environment"] != request.environment
        or manifest["profile"] != request.profile
        or manifest["pr"] != request.pr
    ):
        raise ValueError("Staged destination mismatch")
    producer_order(manifest)
    generated = {"index.html", "manifest.json", "tests/index.html", "reports/index.html"}
    actual = {}
    seen = set()
    for path in staged.rglob("*"):
        relative = path.relative_to(staged)
        if path.is_symlink() or any(p.casefold() == ".git" for p in relative.parts):
            raise ValueError("Unsafe path in staged publication")
        if path.is_file():
            name = relative.as_posix()
            seen.add(name)
            if name in generated:
                continue
            if (
                not name.startswith(("documentation/", "downloads/"))
                or (name.startswith("documentation/") and "documentation" not in request.groups)
                or (name.startswith("downloads/") and "products" not in request.groups)
            ):
                raise ValueError("Unexpected staged file")
            actual[name] = fingerprint(path)
    if not generated <= seen or actual != manifest["files"]:
        raise ValueError("Staged content checksum or inventory mismatch")
    if "documentation" in request.groups and "documentation/index.html" not in actual:
        raise ValueError("Missing staged documentation")
    if "products" in request.groups and (
        len([p for p in actual if p.startswith("downloads/")]) != 2
        or {str(PurePosixPath(p).parent) for p in actual if p.startswith("downloads/")}
        != {"downloads/ci", "downloads/library"}
    ):
        raise ValueError("Missing staged wheels")
    return manifest


def pages_index(root: Path) -> None:
    """Regenerate the small overview from the current snapshot only."""
    destinations = [
        name for name in ("main", "dev") if (_directory(root, name) / "manifest.json").is_file()
    ]
    test = _directory(root, "test")
    if test.is_dir():
        destinations.extend(
            f"test/{p.name}"
            for p in sorted(test.iterdir())
            if re.fullmatch(r"pr-[1-9][0-9]*", p.name)
            and (_directory(root, f"test/{p.name}") / "manifest.json").is_file()
        )
    links = "".join(
        f'<li><a href="{html.escape(name)}/">{html.escape(name)}</a></li>' for name in destinations
    )
    index = root / "index.html"
    if index.is_symlink():
        raise ValueError("Unsafe Pages index")
    index.write_text(
        '<!doctype html><meta charset="utf-8"><title>CI publications</title>'
        f"<h1>CI publications</h1><ul>{links}</ul>",
        encoding="utf-8",
    )


def apply_pages(root: Path, staged: Path, request: Publication) -> None:
    """Update one environment/PR and preserve all other published content."""
    manifest = _assert_public(staged, request)
    _replace(_directory(root, request.directory), staged, manifest)
    pages_index(root)


def remove_preview(root: Path, pr: int) -> bool:
    """Remove only the specified TEST directory; caller verifies PR is closed."""
    directory = _directory(root, Publication("test", "report", pr).directory)
    if not directory.exists():
        return False
    shutil.rmtree(directory)
    pages_index(root)
    return True
