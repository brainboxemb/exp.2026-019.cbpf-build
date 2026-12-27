"""
---
kind: implementation
component: partition
purpose: "Split build output into separate artifact directories for GitHub Actions uploads."
context:
  architecture: ci/docs/architecture/publication.md
---
"""

import shutil
from pathlib import Path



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
