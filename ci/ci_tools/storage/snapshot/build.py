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
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

from ..refs import is_build_branch
from .logs import BuildLogHistory
from .metadata import producer_order, read_snapshot_json
from .workflows import WorkflowStorage


@dataclass(frozen=True)
class BuildSnapshot:
    """Update a build checkout from one run's original files and record."""

    source: Path
    record: dict

    def apply(self, root: Path) -> None:
        """Keep the latest job record and each workflow's own run and commit.

        Implements hosted-publication-01.
        Implements hosted-publication-08.
        """
        record = self.record
        if not is_build_branch(record["target"]):
            raise ValueError("Invalid build target")
        order = producer_order(record)
        build = record.get("build") or {}
        independent = "workflow_results" in build or (root / "output").exists()
        previous = root / "record.json"
        old = read_snapshot_json(previous) if previous.exists() else None
        latest = True
        if old is not None:
            if any(old.get(k) != record[k] for k in ("repository", "target")):
                raise ValueError("Build target identity mismatch")
            independent = independent or old.get("storage_schema") == 2
            old_order = producer_order(old)
            latest = order >= old_order
            if not latest and (
                not independent
                or not build.get("workflow_results")
                or record.get("output_evidence") != "verified"
            ):
                raise ValueError("Cannot replace a newer snapshot")
            if old_order == order:
                self._check_same_attempt(old)

        # Stage the files to keep before clearing the checkout.
        with TemporaryDirectory() as directory:
            staged = Path(directory)
            history = staged / "logs"
            history.mkdir()
            log_name = BuildLogHistory(root, history).stage(self.source, old, record)
            workflows = staged / "output"
            workflows.mkdir()
            claimed = set()
            if independent:
                claimed = WorkflowStorage(root, self.source, workflows, old, record).stage()
            if latest:
                self._replace_output(root, claimed)
                stored = {**record, **({"build_log": log_name} if log_name else {})}
                if independent:
                    stored["storage_schema"] = 2
                (root / "record.json").write_text(
                    json.dumps(stored, indent=2) + "\n", encoding="utf-8"
                )
            else:
                # Older recovery may fill a workflow, but cannot replace the latest job record.
                _remove(root / "output")
                _remove(root / "logs/build")
            if any(workflows.iterdir()):
                shutil.copytree(workflows, root / "output")
            if any(history.iterdir()):
                shutil.copytree(history, root / "logs/build")

    def _check_same_attempt(self, old: dict) -> None:
        record = self.record
        if any(old.get(k) != record[k] for k in ("run_id", "head_sha", "conclusion")):
            raise ValueError("Build attempt identity mismatch")
        if old.get("output_evidence") == "verified" and record["output_evidence"] != "verified":
            detail = "; ".join(record.get("output_errors", []))
            raise ValueError(
                "Cannot erase verified output with incomplete recovery"
                + (f": {detail}" if detail else "")
            )

    def _replace_output(self, root: Path, claimed: set[str]) -> None:
        for path in root.iterdir():
            if path.name != ".git":
                _remove(path)
        for path in sorted(self.source.rglob("*")):
            relative = path.relative_to(self.source)
            name = relative.as_posix()
            if path.is_symlink() or any(p.casefold() == ".git" for p in relative.parts):
                raise ValueError("Unsafe build output")
            if path.is_file():
                if name == "record.json" or name.startswith(("logs/build/", "output/")):
                    raise ValueError("Reserved build record path")
                if name == "logs/woodpecker.log" or name in claimed:
                    # The original artifact keeps these files at their original paths.
                    continue
                target = root / name
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(path, target)


def _remove(path: Path) -> None:
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    else:
        path.unlink(missing_ok=True)
