"""Inventory completed build output for selective publication and provenance.

---
kind: implementation
component: manifest
purpose: "Inventory completed build output for selective publication and provenance."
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
    """Record actual regular files after reporting; refuse symlinks.

    Auxiliary promotion staging and benchmark samples are not primary
    publication products. The manifest is not a signature: later publication
    verifies producer identity and selected bytes independently.
    """
    start = perf_counter()
    name = "job.json" if (root / "job.json").is_file() else "run.json"
    run = json.loads((root / name).read_text(encoding="utf-8"))
    files = {name: fingerprint(root / name)}
    for group in GROUPS:
        directory = root / group
        if directory.is_symlink():
            raise ValueError(f"Unexpected symlink: {group}")
        for path in sorted(directory.rglob("*")):
            if path.is_symlink():
                raise ValueError(f"Unexpected symlink: {path.relative_to(root)}")
            if path.is_file():
                files[path.relative_to(root).as_posix()] = fingerprint(path)
    context = root / "context"
    context_files = {}
    if context.is_symlink():
        raise ValueError("Unexpected symlink: context")
    for path in sorted(context.rglob("*")):
        if path.is_symlink():
            raise ValueError("Unexpected symlink in context")
        if path.is_file():
            context_files[path.relative_to(root).as_posix()] = fingerprint(path)
    manifest = {"schema_version": 2 if name == "job.json" else 1,
                "producer": run if name == "job.json" else run["metadata"],
                "passed": run["passed"], "files": files,
                "inventory_duration_s": perf_counter() - start}
    # Separate inventory preserves compatibility with older MAIN publishers.
    if context_files:
        manifest["context_files"] = context_files
    (root / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest
