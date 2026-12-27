"""
---
kind: implementation
component: layout
purpose: "Choose the output directory for a build or command."
context:
  architecture: ci/docs/architecture/publication.md
---
"""

import os
from pathlib import Path
from uuid import uuid4


def output_directory(kind: str = "runs", root: Path | None = None) -> Path:
    """Use the GitHub run and attempt numbers, or a random ID for local runs."""
    run_id = os.getenv("GITHUB_RUN_ID")
    attempt = os.getenv("GITHUB_RUN_ATTEMPT")
    identifier = f"{run_id}-{attempt}" if run_id and attempt else uuid4().hex
    return (root or Path.cwd()) / "build" / kind / identifier


def evidence_root(output: Path, kind: str) -> Path:
    """Find the report folder in current and older artifact layouts."""
    name = "run" if kind == "build" else "command"
    if (
        (output / f"{name}.json").is_file()
        or (kind == "build" and (output / "job.json").is_file())
        or not (output / name).is_dir()
    ):
        return output
    return output / name
