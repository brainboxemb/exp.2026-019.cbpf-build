"""Replace a build snapshot with one retained attempt.

---
kind: implementation
component: snapshot-content
purpose: "Replace a build snapshot with one retained attempt."
context:
  architecture: ci/docs/architecture/publication.md
---
"""

import json
import shutil
from pathlib import Path

from ..refs import is_build_branch
from .metadata import producer_order, read_snapshot_json


def _write_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def apply_build_output(root: Path, source: Path, record: dict) -> None:
    """Replace the entire target with one attempt; refuse older or mixed output.

    Implements hosted-publication-01.
    """
    if not is_build_branch(record["target"]):
        raise ValueError("Invalid build target")
    producer_order(record)
    previous = root / "record.json"
    if previous.exists():
        old = read_snapshot_json(previous)
        if any(old.get(k) != record[k] for k in ("repository", "target")):
            raise ValueError("Build target identity mismatch")
        if producer_order(old) > producer_order(record):
            raise ValueError("Cannot replace a newer snapshot")
        if producer_order(old) == producer_order(record):
            if any(old.get(k) != record[k] for k in ("run_id", "head_sha", "conclusion")):
                raise ValueError("Build attempt identity mismatch")
            if old.get("output_evidence") == "verified" and record["output_evidence"] != "verified":
                detail = "; ".join(record.get("output_errors", []))
                raise ValueError(
                    "Cannot erase verified output with incomplete recovery"
                    + (f": {detail}" if detail else "")
                )
    for path in root.iterdir():
        if path.name == ".git":
            continue
        if path.is_dir() and not path.is_symlink():
            shutil.rmtree(path)
        else:
            path.unlink()
    for path in sorted(source.rglob("*")):
        name = path.relative_to(source).as_posix()
        if path.is_symlink() or any(p.casefold() == ".git" for p in path.relative_to(source).parts):
            raise ValueError("Unsafe build output")
        if path.is_file():
            if name == "record.json":
                raise ValueError("Reserved build record path")
            target = root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, target)
    _write_json(root / "record.json", record)
