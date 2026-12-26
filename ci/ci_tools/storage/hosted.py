"""
---
kind: implementation
component: hosted-storage
purpose: >-
  Validate a native CI attempt and retain its build output and successful context in Git.
  Recover exact build output without updating context or Pages. Share attempt preparation with
  publication, but never invoke publication from storage.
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
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from zipfile import BadZipFile

from .build_output import collect_output, target_branch
from .run_history import build_record, read_attempt_evidence, read_run
from .run_record import native_record
from .snapshot.build import apply_build_output
from .snapshot.context import apply_context
from .snapshot.git import update_snapshot


@contextmanager
def attempt_report(repository: str, run: int, attempt: int, output: Path) -> Iterator[dict]:
    """Retain the existing hosted operation report on success or expected failure."""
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


def prepare_attempt(
    repository: str,
    run: int,
    attempt: int,
    source: Path,
    transfers: list[dict],
    *,
    within_run: bool = False,
    local: bool = False,
    build_outcome: str | None = None,
) -> tuple[dict, dict, str | None]:
    """Read one producer and verify available output without updating any refs.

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
            if build is not None and (build.get("exit_code") == 0) != (
                producer["conclusion"] == "success"
            ):
                raise ValueError("Local build outcome mismatch")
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
    return producer, record, evidence_error


def require_complete(record: dict, evidence_error: str | None) -> None:
    """Refuse further processing of missing or invalid attempt output."""
    if evidence_error is not None or record["output_errors"] or record["missing_files"]:
        raise ValueError(
            evidence_error
            or "; ".join(record["output_errors"])
            or "Missing retained files: " + ", ".join(record["missing_files"])
        )


def record_snapshot(report: dict, branch: str, mutation, **kwargs) -> None:
    """Apply one guarded snapshot update and report its observed duration."""
    begin = perf_counter()
    remote = f"https://github.com/{report['repository']}.git"
    sha = update_snapshot(remote, branch, mutation, **kwargs)
    report["snapshots"][branch] = {"sha": sha, "duration_s": perf_counter() - begin}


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
    """Store current output or recover an exact retained build attempt.

    Implements hosted-publication-01.
    Implements hosted-publication-06.

    Basic storage also updates successful context if present. Exact recovery
    updates only build output. Neither operation prepares or deploys Pages.
    """
    if operation not in ("basic", "store") or (within_run and operation != "basic"):
        raise ValueError("Invalid publication operation")
    if (local_source is None) != (build_outcome is None) or (
        local_source is not None and not within_run
    ):
        raise ValueError("Local storage requires a current execution outcome")
    with attempt_report(repository, run, attempt, output) as report:
        with TemporaryDirectory() as directory:
            source = local_source if local_source is not None else Path(directory) / "source"
            producer, record, error = prepare_attempt(
                repository,
                run,
                attempt,
                source,
                report["artifacts"],
                within_run=within_run,
                local=local_source is not None,
                build_outcome=build_outcome,
            )
            target = record["target"]

            def verify_target():
                if target_branch(repository, producer, record) != target:
                    raise ValueError("Build target changed before update")

            # Retain native failure/invalid evidence before refusing further processing.
            record_snapshot(
                report,
                target,
                lambda root: apply_build_output(root, source, record),
                verify=verify_target,
            )
            require_complete(record, error)
            if operation == "basic":
                _store_context(report, producer, record, source, verify_target)
    return report


def _store_context(report, producer, record, source, verify_target) -> None:
    """Update context only when the successful attempt actually produced it."""
    repository = report["repository"]
    if (
        record["build"] is not None
        and producer["conclusion"] == "success"
        and producer["event"] in ("push", "workflow_dispatch")
        and json.loads((source / "manifest.json").read_text(encoding="utf-8")).get(
            "context_files"
        )
    ):
        branch = record["target"].removeprefix("build/")
        pr = None
        if branch.startswith("pr-"):
            pr = int(branch.removeprefix("pr-"))
            if (
                producer["event"] != "workflow_dispatch"
                or producer.get("requested_pr") != pr
            ):
                raise ValueError(
                    "PR context requires a trusted explicit source request"
                )
        record_snapshot(
            report,
            f"doc/{branch}",
            lambda root: apply_context(
                root,
                source,
                repository=repository,
                branch=branch,
                revision=producer["head_sha"],
                run=report["run_id"],
                attempt=report["attempt"],
                run_number=producer["run_number"],
                source_branch=producer["head_branch"],
                pr=pr,
            ),
            verify=verify_target,
            **({"repository": repository} if pr is not None else {}),
        )
