"""
---
kind: implementation
component: snapshot-content
purpose: >-
  Save each workflow under output/<workflow>/, with its run ID, attempt, commit and file hashes.
  Keep output from workflows that did not run.
context:
  architecture: ci/docs/architecture/publication.md
  requirements: ci/docs/design/hosted-publication.yml
---
"""

import json
import re
import shutil
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from ..artifacts import fingerprint
from ..evidence import read_json, relative_path, safe_file
from ..workflow_evidence import validate_workflow_results
from .metadata import producer_order, read_snapshot_json

_WORKFLOW = re.compile(r"[a-z][a-z0-9-]*")

# Paths used to find workflow files when reading an older build branch.
_LEGACY_PATHS = {
    "ci-pytest": ["tests/ci-unit.xml"],
    "ci-behave": ["tests/behave"],
    "library-pytest": ["tests/library-test.xml"],
    "context": ["context"],
    "docs": ["documentation"],
    "packages": ["products"],
}


def _inventory(source: Path) -> dict:
    manifest = read_json(source, "manifest.json")
    return {**manifest["files"], **manifest.get("context_files", {})}


def _owned(inventory: dict, paths: list[str]) -> dict:
    declared = [relative_path(value) for value in paths]
    return {
        name: info
        for name, info in inventory.items()
        if any(
            relative_path(name) == path or path in PurePosixPath(name).parents for path in declared
        )
    }


@dataclass(frozen=True)
class WorkflowOutput:
    """One workflow's files, original build identity and actual exit code."""

    source: Path
    name: str
    record: dict
    exit_code: int | None
    files: dict

    def metadata(self) -> dict:
        """Return the record.json contents for this workflow."""
        code = self.exit_code
        return {
            **{
                key: self.record[key]
                for key in ("repository", "target", "run_id", "run_number", "attempt", "head_sha")
            },
            "workflow": self.name,
            "exit_code": code,
            "result": "unavailable" if code is None else "success" if code == 0 else "failure",
            "parameters": (self.record.get("build") or {}).get("parameters"),
            "files": self.files,
        }

    def check_replacement(self, previous: Path) -> None:
        """Refuse an older result or changed files from an already stored attempt."""
        if not previous.exists():
            return
        existing = read_snapshot_json(previous)
        old_order = producer_order(existing)
        new_order = producer_order(self.record)
        if old_order > new_order:
            raise ValueError("Cannot replace newer workflow output: " + self.name)
        if old_order != new_order:
            return
        value = self.metadata()
        if any(
            existing.get(key) != value[key]
            for key in (
                "repository",
                "target",
                "run_id",
                "run_number",
                "attempt",
                "head_sha",
                "workflow",
            )
        ):
            raise ValueError("Workflow attempt identity mismatch")
        if any(existing.get(key) != value[key] for key in ("exit_code", "files", "parameters")):
            raise ValueError("Workflow attempt evidence mismatch")

    def write(self, destination: Path) -> None:
        """Copy checked files and write their record into the temporary snapshot."""
        target = destination / self.name
        if target.exists():
            shutil.rmtree(target)
        target.mkdir()
        for path, info in sorted(self.files.items()):
            original = safe_file(self.source, path)
            if fingerprint(original) != info:
                raise ValueError("Workflow output checksum mismatch")
            copied = target / path
            copied.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(original, copied)
        (target / "record.json").write_text(
            json.dumps(self.metadata(), indent=2) + "\n", encoding="utf-8"
        )


def _copy_existing(root: Path, destination: Path, record: dict) -> None:
    existing = root / "output"
    if existing.is_symlink() or not existing.is_dir():
        raise ValueError("Invalid workflow storage directory")
    for directory in existing.iterdir():
        name = directory.name
        if directory.is_symlink() or not directory.is_dir() or not _WORKFLOW.fullmatch(name):
            raise ValueError("Invalid stored workflow directory")
        metadata = read_snapshot_json(directory / "record.json")
        producer_order(metadata)
        if any(metadata.get(key) != record[key] for key in ("repository", "target")) or (
            metadata.get("workflow") != name
        ):
            raise ValueError("Workflow output identity mismatch")
        for path in directory.rglob("*"):
            if path.is_symlink() or any(
                part.casefold() == ".git" for part in path.relative_to(directory).parts
            ):
                raise ValueError("Unsafe stored workflow output")
        shutil.copytree(directory, destination / name)


def _migrate_flat(root: Path, destination: Path, old: dict | None) -> None:
    if (
        old is None
        or old.get("output_evidence") != "verified"
        or not (root / "manifest.json").is_file()
    ):
        return
    inventory = _inventory(root)
    build = old.get("build") or {}
    names = build.get("workflows", [])
    if "job.json" in inventory:
        original = safe_file(root, "job.json")
        if fingerprint(original) != inventory["job.json"]:
            raise ValueError("Legacy job evidence checksum mismatch")
        parameters = read_json(root, "job.json").get("parameters")
        if isinstance(parameters, dict) and all(
            isinstance(key, str) and isinstance(value, str) for key, value in parameters.items()
        ):
            old = {**old, "build": {**build, "parameters": parameters}}
    for name in names:
        if name not in _LEGACY_PATHS:
            continue
        files = _owned(inventory, _LEGACY_PATHS[name])
        if files:
            # Older job reports have no exit code for each workflow.
            WorkflowOutput(root, name, old, None, files).write(destination)


class WorkflowStorage:
    """Stage retained and incoming workflow output for one build branch update."""

    def __init__(
        self, root: Path, source: Path, destination: Path, old: dict | None, record: dict
    ) -> None:
        self.root = root
        self.source = source
        self.destination = destination
        self.old = old
        self.record = record

    def stage(self) -> set[str]:
        """Keep unexecuted workflows and return the paths stored by this attempt.

        Implements hosted-publication-01.
        Implements hosted-publication-02.

        Work only in a temporary directory. Missing or invalid output must
        not replace the previous verified files.
        """
        existing = self.root / "output"
        if existing.exists() or existing.is_symlink():
            _copy_existing(self.root, self.destination, self.record)
        else:
            _migrate_flat(self.root, self.destination, self.old)
        build = self.record.get("build") or {}
        if "workflow_results" not in build:
            return set()
        results = validate_workflow_results(build["workflows"], build["workflow_results"])
        if self.record.get("output_evidence") != "verified" or not results:
            return set()
        inventory = _inventory(self.source)
        claimed = set()
        for name, result in sorted(results.items()):
            if not _WORKFLOW.fullmatch(name):
                raise ValueError("Invalid workflow name")
            files = _owned(inventory, result["paths"])
            output = WorkflowOutput(self.source, name, self.record, result["exit_code"], files)
            output.check_replacement(self.destination / name / "record.json")
            output.write(self.destination)
            claimed.update(files)
        return claimed
