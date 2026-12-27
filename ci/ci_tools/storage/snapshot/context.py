"""
---
kind: implementation
component: snapshot-content
purpose: >-
  Check a saved navigation index against the source commit and file hashes,
  then replace the files on its doc/* branch.
context:
  architecture: ci/docs/architecture/publication.md
---
"""

import shutil
from pathlib import Path, PurePosixPath

from ...documentation.context_layout import (
    CURRENT_LAYOUT,
    GENERATOR,
    LEGACY_LAYOUT,
    ContextLayout,
    existing_manifest,
)
from ..artifacts import fingerprint
from ..evidence import RetainedReport, safe_file
from .metadata import producer_order


def _read_manifest(path: Path) -> dict:
    """Read the index manifest and raise ValueError for invalid YAML or a non-dictionary."""
    import yaml

    try:
        value = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ValueError("Invalid context manifest") from exc
    if not isinstance(value, dict):
        raise ValueError("Invalid context manifest")
    return value


def apply_context(
    root: Path,
    source: Path,
    *,
    repository: str,
    branch: str,
    revision: str,
    run: int,
    attempt: int,
    run_number: int,
    source_branch: str | None = None,
    pr: int | None = None,
) -> None:
    """Copy a checked navigation index into the doc branch checkout without building HTML."""
    import yaml

    if pr is None:
        if branch not in ("main", "dev") or source_branch not in (None, branch):
            raise ValueError("Invalid documentation branch")
        source_branch = branch
    elif (
        type(pr) is not int
        or pr < 1
        or branch != f"pr-{pr}"
        or not source_branch
        or source_branch == "commands"
    ):
        raise ValueError("Invalid PR documentation identity")
    retained = RetainedReport.read(source)
    manifest = retained.manifest(successful=True)
    metadata = retained.metadata
    native = retained.native
    expected = {
        "repository": repository,
        "revision": revision,
        "source_state": "clean",
        "run_id": str(run),
        "run_attempt": str(attempt),
        "ref": f"refs/heads/{source_branch}",
    }
    if (
        metadata.get("event") not in ("push", "workflow_dispatch")
        or (
            pr is not None
            and (
                not native
                or metadata.get("event") != "workflow_dispatch"
                or type(metadata.get("pr")) is not int
                or metadata["pr"] != pr
            )
        )
        or any(metadata.get(key) != value for key, value in expected.items())
    ):
        raise ValueError("Context producer mismatch")
    inventory = manifest["context_files"]
    names = (
        CURRENT_LAYOUT
        if f"context/{CURRENT_LAYOUT.manifest_name}" in inventory
        else LEGACY_LAYOUT
    )
    manifest_name = names.manifest_name
    catalog_name = names.catalog_name
    if not {f"context/{manifest_name}", f"context/{catalog_name}"} <= set(inventory):
        raise ValueError("Incomplete context inventory")
    context = _read_manifest(safe_file(source, f"context/{manifest_name}"))
    layout = ContextLayout(context.get("schema_version"))
    if (
        context.get("generator") != GENERATOR
        or context.get("source_revision") != revision
        or context.get("source_state") != "clean"
        or context.get("entry") != catalog_name
        or layout.manifest_name != manifest_name
    ):
        raise ValueError("Context source identity mismatch")
    layout.check_inventory(set(inventory))
    actual = {}
    for path in (source / "context").rglob("*"):
        if path.is_symlink():
            raise ValueError("Unsafe context file")
        if path.is_file():
            name = path.relative_to(source).as_posix()
            relative = path.relative_to(source / "context")
            if not layout.allows(relative):
                raise ValueError("Unexpected context file")
            actual[name] = fingerprint(path)
    if actual != inventory:
        raise ValueError("Context inventory or checksum mismatch")
    publication = {
        "repository": repository,
        "branch": branch,
        "revision": revision,
        "run_id": run,
        "attempt": attempt,
        "run_number": run_number,
    }
    if pr is not None:
        publication.update(pr=pr, source_branch=source_branch)
    producer_order(publication)
    previous = existing_manifest(root)
    entries = [path for path in root.iterdir() if path.name != ".git"]
    if entries:
        if previous.is_symlink() or not previous.is_file():
            raise ValueError("Not a generated documentation snapshot")
        existing = _read_manifest(previous)
        if (
            existing.get("generator") != GENERATOR
            or existing["publication"]["branch"] != branch
            or (
                pr is not None
                and (
                    existing["publication"].get("pr") != pr
                    or existing["publication"].get("repository") != repository
                )
            )
        ):
            raise ValueError("Documentation snapshot identity mismatch")
        if producer_order(existing["publication"]) > producer_order(publication):
            raise ValueError("Cannot replace a newer documentation snapshot")
    for path in entries:
        if path.is_dir() and not path.is_symlink():
            shutil.rmtree(path)
        else:
            path.unlink()
    for name in sorted(inventory):
        path = safe_file(source, name)
        target = root / PurePosixPath(name).relative_to("context")
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, target)
        if fingerprint(target) != inventory[name]:
            raise ValueError("Copied context checksum mismatch")
    context["publication"] = publication
    (root / manifest_name).write_text(
        yaml.safe_dump(context, sort_keys=False, allow_unicode=True), encoding="utf-8"
    )
