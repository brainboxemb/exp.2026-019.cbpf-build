"""
---
kind: implementation
component: hosted-storage
purpose: >-
  Save CI results to build/* and, on success, the navigation index to doc/*.
  Restore files from an earlier GitHub Actions run without changing doc/* or gh-pages.
context:
  architecture: ci/docs/architecture/publication.md
  requirements: ci/docs/design/hosted-publication.yml
---
"""

import json
import os
import subprocess
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from typing import Self
from zipfile import BadZipFile

from .build_output import collect_output, target_branch
from .run_history import build_record, read_attempt_evidence, read_run
from .run_record import native_record
from .snapshot.build import apply_build_output
from .snapshot.context import apply_context
from .snapshot.git import update_snapshot


@contextmanager
def attempt_report(repository: str, run: int, attempt: int, output: Path) -> Iterator[dict]:
    """Write publication.json even if saving or publishing files fails."""
    output.mkdir(parents=True, exist_ok=False)
    report = {
        "repository": repository,
        "run_id": run,
        "attempt": attempt,
        "artifacts": [],
        "snapshots": {},
        "pages_state": "not requested",
        "status": "failed",
        "publisher_revision": os.getenv("PUBLICATION_REVISION"),
    }
    start = perf_counter()
    try:
        yield report
        report["status"] = "success"
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        BadZipFile,
        subprocess.CalledProcessError,
    ) as exc:
        report["error"] = str(exc)
    finally:
        report["duration_s"] = perf_counter() - start
        (output / "publication.json").write_text(
            json.dumps(report, indent=2) + "\n", encoding="utf-8"
        )


@dataclass(frozen=True)
class BuildAttempt:
    """The checked GitHub run and files read from local output or saved artifacts."""

    repository: str
    source: Path
    producer: dict
    record: dict
    evidence_error: str | None
    target: str

    @classmethod
    def read(
        cls,
        repository: str,
        run: int,
        attempt: int,
        source: Path,
        transfers: list[dict],
        *,
        within_run: bool = False,
        local: bool = False,
        build_outcome: str | None = None,
    ) -> Self:
        """Read the run and check its report and files without pushing to Git.

        Implements hosted-publication-05.
        """
        if not local:
            source.mkdir()
        producer = read_run(
            repository,
            run,
            attempt,
            build_job=within_run,
            build_outcome=build_outcome,
            source=source,
            transfers=transfers if not local else None,
        )
        if not local:
            preloaded = transfers[0] if transfers else None
            transfer, record, evidence_error = read_attempt_evidence(
                source, producer, repository, transfer=preloaded
            )
            if transfer is not None and preloaded is None:
                transfers.append(transfer)
        else:
            evidence_error = None
            try:
                build = build_record(source, producer, repository)
                record = native_record(producer, repository, build)
            except (OSError, ValueError, KeyError, TypeError) as exc:
                evidence_error = str(exc)
                record = native_record(producer, repository, evidence_invalid=True)
        target = target_branch(repository, producer, record)
        record["target"] = target
        collect_output(
            repository,
            producer,
            source,
            record,
            transfers,
            local=local,
        )
        return cls(repository, source, producer, record, evidence_error, target)

    def require_complete(self) -> None:
        """Raise an error if files are missing or their checks fail."""
        errors = self.record["output_errors"]
        missing = self.record["missing_files"]
        if self.evidence_error is not None or errors or missing:
            raise ValueError(
                self.evidence_error
                or "; ".join(errors)
                or "Missing retained files: " + ", ".join(missing)
            )

    def verify_target(self) -> None:
        """Check that the requested source still belongs to the same build branch."""
        if target_branch(self.repository, self.producer, self.record) != self.target:
            raise ValueError("Build target changed before update")


def record_snapshot(report: dict, branch: str, mutation, **kwargs) -> None:
    """Update a Git branch and record its new commit SHA and elapsed time."""
    begin = perf_counter()
    remote = f"https://github.com/{report['repository']}.git"
    sha = update_snapshot(remote, branch, mutation, **kwargs)
    report["snapshots"][branch] = {"sha": sha, "duration_s": perf_counter() - begin}


class StorageMode(StrEnum):
    """Current build storage can also update docs; recovery only updates build output."""

    CURRENT = "basic"
    RECOVERY = "store"


class BuildStorage:
    """Store one build attempt without publishing a website."""

    def __init__(
        self,
        repository: str,
        run: int,
        attempt: int,
        output: Path,
        *,
        operation: str = StorageMode.CURRENT,
        within_run: bool = False,
        local_source: Path | None = None,
        build_outcome: str | None = None,
    ) -> None:
        try:
            self.mode = StorageMode(operation)
        except ValueError as exc:
            raise ValueError("Invalid publication operation") from exc
        if within_run and self.mode is not StorageMode.CURRENT:
            raise ValueError("Invalid publication operation")
        if (local_source is None) != (build_outcome is None) or (
            local_source is not None and not within_run
        ):
            raise ValueError("Local storage requires a current execution outcome")
        self.repository = repository
        self.run_id = run
        self.attempt = attempt
        self.output = output
        self.within_run = within_run
        self.local_source = local_source
        self.build_outcome = build_outcome

    def run(self) -> dict:
        """Save the build result and update the documentation index when allowed.

        Implements commands-04.
        Implements hosted-publication-01.
        Implements hosted-publication-02.
        Implements hosted-publication-06.
        """
        with (
            attempt_report(self.repository, self.run_id, self.attempt, self.output) as report,
            TemporaryDirectory() as directory,
        ):
            source = self.local_source or Path(directory) / "source"
            build = BuildAttempt.read(
                self.repository,
                self.run_id,
                self.attempt,
                source,
                report["artifacts"],
                within_run=self.within_run,
                local=self.local_source is not None,
                build_outcome=self.build_outcome,
            )
            # Save the build result even on failure, then report missing or invalid files.
            record_snapshot(
                report,
                build.target,
                lambda root: apply_build_output(root, build.source, build.record),
                verify=build.verify_target,
            )
            build.require_complete()
            if self.mode is StorageMode.CURRENT:
                self._store_context(report, build)
        return report

    def _store_context(self, report: dict, build: BuildAttempt) -> None:
        """Update doc/* only if the build succeeded and produced a navigation index."""
        producer = build.producer
        source = build.source
        if (
            build.record["build"] is None
            or producer["conclusion"] != "success"
            or producer["event"] not in ("push", "workflow_dispatch")
            or not json.loads((source / "manifest.json").read_text(encoding="utf-8")).get(
                "context_files"
            )
        ):
            return
        branch = build.target.removeprefix("build/")
        pr = None
        if branch.startswith("pr-"):
            pr = int(branch.removeprefix("pr-"))
            if producer["event"] != "workflow_dispatch" or producer.get("requested_pr") != pr:
                raise ValueError("PR context requires a trusted explicit source request")
        record_snapshot(
            report,
            f"doc/{branch}",
            lambda root: apply_context(
                root,
                source,
                repository=self.repository,
                branch=branch,
                revision=producer["head_sha"],
                run=self.run_id,
                attempt=self.attempt,
                run_number=producer["run_number"],
                source_branch=producer["head_branch"],
                pr=pr,
            ),
            verify=build.verify_target,
            **({"repository": self.repository} if pr is not None else {}),
        )


def store_run(
    repository: str,
    run: int,
    attempt: int,
    output: Path,
    *,
    operation: str = "basic",
    within_run: bool = False,
    local_source: Path | None = None,
    build_outcome: str | None = None,
) -> dict:
    """Run a build storage operation for existing CLI and command callers."""
    return BuildStorage(
        repository,
        run,
        attempt,
        output,
        operation=operation,
        within_run=within_run,
        local_source=local_source,
        build_outcome=build_outcome,
    ).run()
