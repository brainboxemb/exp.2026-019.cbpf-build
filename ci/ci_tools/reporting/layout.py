"""Canonical per-invocation output paths.

---
kind: implementation
component: layout
purpose: "Canonical per-invocation output paths."
context:
  architecture: ci/docs/architecture/publication.md
---
"""

import os
from pathlib import Path
from uuid import uuid4


def output_directory(kind: str = "runs", root: Path | None = None) -> Path:
    """Choose one hosted attempt directory or a unique local invocation."""
    run_id = os.getenv("GITHUB_RUN_ID")
    attempt = os.getenv("GITHUB_RUN_ATTEMPT")
    identifier = f"{run_id}-{attempt}" if run_id and attempt else uuid4().hex
    return (root or Path.cwd()) / "build" / kind / identifier


def evidence_root(output: Path, kind: str) -> Path:
    """Read current flat artifacts and the earlier nested artifact format."""
    name = "run" if kind == "build" else "command"
    if (
        (output / f"{name}.json").is_file()
        or (kind == "build" and (output / "job.json").is_file())
        or not (output / name).is_dir()
    ):
        return output
    return output / name
