"""
---
kind: implementation
component: partition
purpose: "Split build output into separate artifact directories for GitHub Actions uploads."
context:
  architecture: ci/docs/architecture/publication.md
---
"""

import argparse
import shutil
from pathlib import Path

from ..documentation.header import module_purpose


def partition(source: Path, destination: Path) -> None:
    """Copy files into each artifact directory without changing their relative paths.

    A report-only download contains manifest, run record and summaries, not
    the site, wheels or raw diagnostic files. All other output is retained
    in diagnostics, including early failures and optional benchmarks.
    """
    destination.mkdir(parents=True, exist_ok=False)
    if not source.is_dir():
        return
    for path in sorted(source.rglob("*")):
        if path.is_symlink():
            raise ValueError(f"Unexpected symlink in build evidence: {path.name}")
        if not path.is_file():
            continue
        relative = path.relative_to(source)
        first = relative.parts[0]
        if first in ("documentation", "products", "context"):
            group = first
        elif relative.as_posix() in ("manifest.json", "run.json", "job.json") or first == "reports":
            group = "report"
        else:
            group = "diagnostics"
        target = destination / group / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, target)


def partition_cli(argv: list[str]) -> int:
    """Create separate artifact directories without copying a file into more than one group."""
    parser = argparse.ArgumentParser(description=module_purpose(__doc__))
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    partition(args.source, args.output)
    return 0
