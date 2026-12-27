"""
---
kind: implementation
component: manifest
purpose: "Write manifest.json with the build result, file names, sizes and SHA-256 hashes."
context:
  architecture: ci/docs/architecture/publication.md
---
"""

import json
from pathlib import Path
from time import perf_counter

from .artifacts import fingerprint

GROUPS = ("products", "documentation", "tests", "reports", "logs", "timing")


def write_manifest(root: Path) -> dict:
    """List and hash regular output files after reports have been written.

    Include only files in GROUPS and context/. Reject symlinks in those folders.
    Publication must check the GitHub run as well as the hashes in this file.
    """
    start = perf_counter()
    name = "job.json" if (root / "job.json").is_file() else "run.json"
    run = json.loads((root / name).read_text(encoding="utf-8"))
    files = {name: fingerprint(root / name)}
    context_files = {}
    for group in (*GROUPS, "context"):
        directory = root / group
        inventory = context_files if group == "context" else files
        if directory.is_symlink():
            raise ValueError(f"Unexpected symlink: {group}")
        for path in sorted(directory.rglob("*")):
            if path.is_symlink():
                raise ValueError(f"Unexpected symlink: {path.relative_to(root)}")
            if path.is_file():
                inventory[path.relative_to(root).as_posix()] = fingerprint(path)
    manifest = {
        "schema_version": 2 if name == "job.json" else 1,
        "producer": run if name == "job.json" else run["metadata"],
        "passed": run["passed"],
        "files": files,
        "inventory_duration_s": perf_counter() - start,
    }
    # Older MAIN publishers expect the original files list without context/.
    if context_files:
        manifest["context_files"] = context_files
    (root / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest
