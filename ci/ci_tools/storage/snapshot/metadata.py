"""Validate snapshot metadata and producer ordering.

---
kind: implementation
component: snapshot
purpose: "Validate snapshot metadata and producer ordering."
context:
  architecture: ci/docs/architecture/publication.md
---
"""

import json
from pathlib import Path


def read_snapshot_json(path: Path) -> dict:
    """Read metadata from a regular snapshot file."""
    if path.is_symlink() or not path.is_file():
        raise ValueError("Missing or unsafe snapshot metadata")
    result = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(result, dict):
        raise ValueError("Invalid snapshot metadata")
    return result


def producer_order(manifest: dict) -> tuple[int, int]:
    """Return the validated native run and attempt ordering key."""
    order = manifest["run_number"], manifest["attempt"]
    if any(type(n) is not int or n < 1 for n in order):
        raise ValueError("Invalid snapshot producer order")
    return order
