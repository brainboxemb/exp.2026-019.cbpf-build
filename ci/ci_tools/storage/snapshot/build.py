"""
---
kind: implementation
component: snapshot-content
purpose: >-
  Update record.json, the output of each workflow and the last ten build logs on a build/* branch.
context:
  architecture: ci/docs/architecture/publication.md
---
"""

import json
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

from ..refs import is_build_branch
from .logs import retain_build_logs
from .metadata import producer_order, read_snapshot_json
from .workflows import stage_workflow_output


def _write_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def apply_build_output(root: Path, source: Path, record: dict) -> None:
    """Update the build branch while keeping each workflow's own run and commit SHA.

    Implements hosted-publication-01.
    Implements hosted-publication-08.
    """
    if not is_build_branch(record["target"]):
        raise ValueError("Invalid build target")
    producer_order(record)
    build = record.get("build") or {}
    independent = "workflow_results" in build or (root / "output").exists()
    previous = root / "record.json"
    old = None
    if previous.exists():
        old = read_snapshot_json(previous)
        if any(old.get(k) != record[k] for k in ("repository", "target")):
            raise ValueError("Build target identity mismatch")
        independent = independent or old.get("storage_schema") == 2
        if producer_order(old) > producer_order(record) and (
            not independent
            or not build.get("workflow_results")
            or record.get("output_evidence") != "verified"
        ):
            raise ValueError("Cannot replace a newer snapshot")
        if producer_order(old) == producer_order(record):
            if any(old.get(k) != record[k] for k in ("run_id", "head_sha", "conclusion")):
                raise ValueError("Build attempt identity mismatch")
            if old.get("output_evidence") == "verified" and record["output_evidence"] != "verified":
                detail = "; ".join(record.get("output_errors", []))
                raise ValueError(
                    "Cannot erase verified output with incomplete recovery"
                    + (f": {detail}" if detail else "")
                )
    latest = old is None or producer_order(record) >= producer_order(old)
    # Copy the logs and workflow outputs we need to keep before clearing the checkout.
    with TemporaryDirectory() as directory:
        staged = Path(directory)
        history = staged / "logs"
        history.mkdir()
        log_name = retain_build_logs(root, source, history, old, record)
        workflows = staged / "output"
        workflows.mkdir()
        claimed = (
            stage_workflow_output(root, source, workflows, old, record) if independent else set()
        )
        if latest:
            _replace_output(root, source, claimed)
            stored = {**record, **({"build_log": log_name} if log_name else {})}
            if independent:
                stored["storage_schema"] = 2
            _write_json(root / "record.json", stored)
        else:
            # An older run may restore a workflow's missing output, but record.json
            # must still describe the latest job.
            _remove(root / "output")
            _remove(root / "logs/build")
        if any(workflows.iterdir()):
            shutil.copytree(workflows, root / "output")
        if any(history.iterdir()):
            shutil.copytree(history, root / "logs/build")


def _remove(path: Path) -> None:
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    else:
        path.unlink(missing_ok=True)


def _replace_output(root: Path, source: Path, claimed: set[str]) -> None:
    for path in root.iterdir():
        if path.name != ".git":
            _remove(path)
    for path in sorted(source.rglob("*")):
        name = path.relative_to(source).as_posix()
        if path.is_symlink() or any(p.casefold() == ".git" for p in path.relative_to(source).parts):
            raise ValueError("Unsafe build output")
        if path.is_file():
            if name == "record.json" or name.startswith(("logs/build/", "output/")):
                raise ValueError("Reserved build record path")
            if name == "logs/woodpecker.log" or name in claimed:
                # These files are already stored separately; the artifact keeps their original paths.
                continue
            target = root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, target)
