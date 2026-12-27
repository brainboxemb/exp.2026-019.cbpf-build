"""
---
kind: implementation
component: evidence
purpose: >-
  Read job.json, run.json and manifest.json. Check the report hash, run details
  and result. Reject paths outside the output directory and symlinks.
context:
  architecture: ci/docs/architecture/publication.md
---
"""

import json
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Self

from ..execution.definition import JobDefinition
from .artifacts import fingerprint

# Older successful MAIN jobs used these two names. They are never executable now.
_LEGACY_MAIN_JOB_FILES = frozenset({"ci/main-job.yml", "ci/jobs/main.yml"})


def relative_path(name: str) -> PurePosixPath:
    """Check that a manifest path is relative, normalized and safe to copy."""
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
    """Find a regular file below root without following symlinks."""
    current = root
    for part in relative_path(name).parts:
        current = current / part
        if current.is_symlink():
            raise ValueError("Symlink in retained output")
    if not current.is_file():
        raise ValueError(f"Missing retained file: {name}")
    return current


def read_json(root: Path, name: str) -> dict:
    """Read a regular JSON file below root and require a dictionary."""
    value = json.loads(safe_file(root, name).read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError("Expected evidence object")
    return value


@dataclass(frozen=True)
class RetainedReport:
    """One saved build report and the directory containing its original files."""

    root: Path
    name: str
    data: dict

    @classmethod
    def read(cls, root: Path) -> Self:
        """Read job.json or the older run.json without modifying it."""
        name = "job.json" if (root / "job.json").exists() else "run.json"
        return cls(root, name, read_json(root, name))

    @property
    def native(self) -> bool:
        """Return whether this is a Woodpecker job report."""
        return self.name == "job.json"

    @property
    def metadata(self) -> dict:
        """Return the original run and source fields."""
        return self.data if self.native else self.data["metadata"]

    @property
    def is_main_job(self) -> bool:
        """Check the recorded MAIN job name and successful native exit code.

        Callers must also verify the producer, report and required product files.
        The older names are accepted only for retained reports.
        """
        if not self.native or self.data["exit_code"] != 0:
            return False
        path = self.data.get("request_file")
        return isinstance(path, str) and (
            path == JobDefinition.MAIN or path in _LEGACY_MAIN_JOB_FILES
        )

    def manifest(self, *, successful: bool = False) -> dict:
        """Check the saved manifest against this report's identity, result and hash.

        Implements hosted-publication-04.

        The caller checks the source commit, target branch and other file hashes.
        """
        manifest = read_json(self.root, "manifest.json")
        passed = self.data["passed"]
        if (
            manifest["schema_version"] != (2 if self.native else 1)
            or manifest["producer"] != self.metadata
            or manifest["passed"] != passed
            or (successful and (manifest["passed"] is not True or passed is not True))
        ):
            raise ValueError("Manifest provenance or result mismatch")
        if fingerprint(safe_file(self.root, self.name)) != manifest["files"].get(self.name):
            raise ValueError("Retained report checksum mismatch")
        return manifest
