"""Inventory completed build output for selective publication and provenance."""

import json
from pathlib import Path
from time import perf_counter

from .artifacts import fingerprint

GROUPS = ("products", "documentation", "tests", "reports", "logs", "timing")


def write_manifest(root: Path) -> dict:
    """Record actual regular files after reporting; refuse symlinks.

    Auxiliary promotion staging and benchmark samples are not primary
    publication products. The manifest is not a signature: later publication
    verifies producer identity and selected bytes independently.
    """
    start = perf_counter()
    run = json.loads((root / "run.json").read_text(encoding="utf-8"))
    files = {"run.json": fingerprint(root / "run.json")}
    for group in GROUPS:
        directory = root / group
        if directory.is_symlink():
            raise ValueError(f"Unexpected symlink: {group}")
        for path in sorted(directory.rglob("*")):
            if path.is_symlink():
                raise ValueError(f"Unexpected symlink: {path.relative_to(root)}")
            if path.is_file():
                files[path.relative_to(root).as_posix()] = fingerprint(path)
    manifest = {"schema_version": 1, "producer": run["metadata"],
                "passed": run["passed"], "files": files,
                "inventory_duration_s": perf_counter() - start}
    (root / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest
