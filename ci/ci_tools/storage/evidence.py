"""
---
kind: implementation
component: evidence
purpose: >-
  Read and verify retained build evidence and manifests. Reject unsafe paths and inconsistent
  retained files before consumers use the output.
context:
  architecture: ci/docs/architecture/publication.md
---
"""

import json
from pathlib import Path, PurePosixPath

from .artifacts import fingerprint

MAIN_REQUEST_FILES = ("ci/main-job.yml", "ci/jobs/main.yml", ".ci/main.yml")


def relative_path(name: str) -> PurePosixPath:
    """Validate a canonical relative inventory path."""
    path = PurePosixPath(name)
    if (
        path.is_absolute()
        or path.as_posix() != name
        or ".." in path.parts
        or not path.parts
        or any(p.casefold() == ".git" for p in path.parts)
        or "\\" in name
        or ":" in name
    ):
        raise ValueError("Invalid manifest path")
    return path


def safe_file(root: Path, name: str) -> Path:
    """Reject traversal, symlinks and special files."""
    current = root
    for part in relative_path(name).parts:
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


def verify_manifest(
    root: Path, name: str, evidence: dict, metadata: dict, *, successful: bool = False
) -> dict:
    """Validate common manifest identity, outcome and original report checksum.

    Implements hosted-publication-04.

    Callers still verify native source identity, target policy and selected files.
    """
    manifest = read_json(root, "manifest.json")
    if (
        manifest["schema_version"] != (2 if name == "job.json" else 1)
        or manifest["producer"] != metadata
        or manifest["passed"] != evidence["passed"]
        or (successful and (manifest["passed"] is not True or evidence["passed"] is not True))
    ):
        raise ValueError("Manifest provenance or result mismatch")
    if fingerprint(safe_file(root, name)) != manifest["files"].get(name):
        raise ValueError("Retained report checksum mismatch")
    return manifest
