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


def _identity(record: dict, name: str) -> dict:
    return {
        **{
            key: record[key]
            for key in ("repository", "target", "run_id", "run_number", "attempt", "head_sha")
        },
        "workflow": name,
    }


def _write_workflow(
    destination: Path, source: Path, record: dict, name: str, result: dict, files: dict
) -> None:
    target = destination / name
    if target.exists():
        shutil.rmtree(target)
    target.mkdir()
    for path, info in sorted(files.items()):
        original = safe_file(source, path)
        if fingerprint(original) != info:
            raise ValueError("Workflow output checksum mismatch")
        copied = target / path
        copied.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(original, copied)
    code = result["exit_code"]
    value = {
        **_identity(record, name),
        "exit_code": code,
        "result": "unavailable" if code is None else "success" if code == 0 else "failure",
        "parameters": (record.get("build") or {}).get("parameters"),
        "files": files,
    }
    (target / "record.json").write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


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
            _write_workflow(destination, root, old, name, {"exit_code": None}, files)


def stage_workflow_output(
    root: Path, source: Path, destination: Path, old: dict | None, record: dict
) -> set[str]:
    """Copy workflow output into a temporary directory and return the paths just stored.

    Implements hosted-publication-01.
    Implements hosted-publication-02.

    Do not replace a workflow's output with an older run.
    A failed workflow may replace its files if their checksums are valid.
    Keep the previous files if the new output is missing or invalid.
    """
    if (root / "output").exists() or (root / "output").is_symlink():
        _copy_existing(root, destination, record)
    else:
        _migrate_flat(root, destination, old)
    build = record.get("build") or {}
    if "workflow_results" not in build:
        return set()
    results = validate_workflow_results(build["workflows"], build["workflow_results"])
    if record.get("output_evidence") != "verified":
        return set()
    if not results:
        return set()
    inventory = _inventory(source)
    claimed = set()
    for name, result in sorted(results.items()):
        if not _WORKFLOW.fullmatch(name):
            raise ValueError("Invalid workflow name")
        files = _owned(inventory, result["paths"])
        previous = destination / name / "record.json"
        if previous.exists():
            existing = read_snapshot_json(previous)
            if producer_order(existing) > producer_order(record):
                raise ValueError("Cannot replace newer workflow output: " + name)
            if producer_order(existing) == producer_order(record):
                if any(
                    existing.get(key) != value for key, value in _identity(record, name).items()
                ):
                    raise ValueError("Workflow attempt identity mismatch")
                if (
                    existing.get("exit_code") != result["exit_code"]
                    or existing.get("files") != files
                    or existing.get("parameters") != build.get("parameters")
                ):
                    raise ValueError("Workflow attempt evidence mismatch")
        _write_workflow(destination, source, record, name, result, files)
        claimed.update(files)
    return claimed
