"""Read retained build evidence and validate file paths.

---
kind: implementation
component: evidence
purpose: "Read retained build evidence and validate file paths."
context:
  architecture: ci/docs/architecture/publication.md
---
"""

import json
from pathlib import Path, PurePosixPath


def safe_file(root: Path, name: str) -> Path:
    """Reject traversal, ambiguous separators, symlinks and special files."""
    path = PurePosixPath(name)
    if (path.is_absolute() or path.as_posix() != name or ".." in path.parts
            or not path.parts or any(p.casefold() == ".git" for p in path.parts)
            or "\\" in name or ":" in name):
        raise ValueError("Invalid manifest path")
    current = root
    for part in path.parts:
        current = current / part
        if current.is_symlink():
            raise ValueError("Symlink in retained output")
    if not current.is_file():
        raise ValueError(f"Missing retained file: {name}")
    return current


def read_json(root: Path, name: str) -> dict:
    """Read a verified regular JSON object from the evidence directory."""
    value = json.loads(safe_file(root, name).read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError("Expected evidence object")
    return value


def read_evidence(root: Path) -> tuple[str, dict, dict]:
    """Read retained job evidence or a schema-1 build record."""
    name = "job.json" if (root / "job.json").exists() else "run.json"
    evidence = read_json(root, name)
    return name, evidence, evidence if name == "job.json" else evidence["metadata"]
