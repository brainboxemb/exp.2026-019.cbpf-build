"""Partition build evidence into independent upload groups without duplication.

---
kind: implementation
component: partition
purpose: "Partition build evidence into independent upload groups without duplication."
context:
  architecture: ci/docs/architecture/publication.md
---
"""

import argparse
import shutil
from pathlib import Path


def partition(source: Path, destination: Path) -> None:
    """Keep canonical relative paths in every artifact, including diagnostics.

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
    """Prepare disjoint artifact directories for native Actions upload."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n---\n", 1)[0])
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    partition(args.source, args.output)
    return 0
