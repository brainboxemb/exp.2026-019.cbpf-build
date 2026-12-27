"""
---
kind: implementation
component: run-history
purpose: >-
  Read a GitHub Actions run and attempt, check its job report against the run,
  and prepare the fields saved in record.json. Missing files are not rebuilt.
context:
  architecture: ci/docs/architecture/publication.md
  requirements: ci/docs/design/hosted-publication.yml
---
"""

import re
import subprocess
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Self
from zipfile import BadZipFile

from ..repository.github import gh_json
from .artifact_download import download_group
from .artifacts import fingerprint
from .evidence import RetainedReport, read_json, safe_file
from .run_record import compact_build, compact_job, native_record, requested_source


def read_run(
    repository: str,
    run: int,
    attempt: int,
    *,
    build_job: bool = False,
    build_outcome: str | None = None,
    source: Path | None = None,
    transfers: list[dict] | None = None,
) -> dict:
    """Read a GitHub Actions attempt and determine its build result."""
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
        raise ValueError("Expected OWNER/REPO")
    if any(type(n) is not int or n < 1 for n in (run, attempt)):
        raise ValueError("Invalid run or attempt")
    producer = gh_json("api", f"repos/{repository}/actions/runs/{run}/attempts/{attempt}")
    if producer["id"] != run or producer["run_attempt"] != attempt:
        raise ValueError("Native attempt mismatch")
    producer = completed_build(
        repository,
        producer,
        build_job=build_job,
        build_outcome=build_outcome,
        source=source,
        transfers=transfers,
    )
    native_record(producer, repository)
    return producer


def completed_build(
    repository: str,
    producer: dict,
    *,
    build_job: bool = False,
    build_outcome: str | None = None,
    api=None,
    source: Path | None = None,
    transfers: list[dict] | None = None,
) -> dict:
    """Find the build step's result, even if a later step failed to save its files.

    Implements hosted-publication-05.
    """
    api = api or gh_json
    producer = requested_source(producer, repository, source=source, transfers=transfers)
    marked_main = (
        producer.get("head_branch") == "main"
        and producer.get("path") == ".github/workflows/ci.yml"
        and producer.get("display_title") == f"CI source {producer['head_sha']} main 0"
    )
    main = (
        producer.get("head_branch") == "main"
        and producer.get("path") == ".github/workflows/ci.yml"
        and producer.get("event") in ("push", "workflow_dispatch")
        and producer["repository"]["full_name"] == repository
        and producer["head_repository"]["full_name"] == repository
        and producer.get("status") == "completed"
    )
    if not (build_job or "controller_sha" in producer or marked_main or main):
        return producer
    if (
        producer["path"] != ".github/workflows/ci.yml"
        or producer["event"] not in ("push", "workflow_dispatch")
        or producer["repository"]["full_name"] != repository
        or producer["head_repository"]["full_name"] != repository
        or not re.fullmatch(r"[0-9a-f]{40}", producer.get("controller_sha", producer["head_sha"]))
        or ("controller_sha" not in producer and producer.get("head_branch") != "main")
    ):
        raise ValueError("Invalid build controller identity")
    run, attempt = producer["id"], producer["run_attempt"]
    response = api(
        "api", f"repos/{repository}/actions/runs/{run}/attempts/{attempt}/jobs?per_page=100"
    )
    jobs = response["jobs"]
    selected = [j for j in jobs if j["name"] in ("Build and test", "Build verification")]
    if response["total_count"] != len(jobs):
        raise ValueError("Incomplete native job response")
    if (
        main
        and not (build_job or marked_main or "controller_sha" in producer)
        and not any(
            step["name"] == "Store build and context"
            for job in selected
            for step in job.get("steps", [])
        )
    ):
        # Older MAIN workflows used the whole workflow result.
        return producer
    if len(selected) != 1:
        raise ValueError("Expected one native build job")
    job = selected[0]
    if job["run_id"] != run or job["run_attempt"] != attempt or type(job["id"]) is not int:
        raise ValueError("Build job identity mismatch")
    steps = job.get("steps", [])
    execution = next((step for step in steps if step["name"] == "Execute selected job"), {})
    combined = any(step["name"] == "Store build and context" for step in steps)
    execution_outcome = None
    if build_outcome is not None:
        # ci.yml passes the completed build step's result while the job is still running.
        if build_outcome not in ("success", "failure", "cancelled", "skipped"):
            raise ValueError("Invalid execution step outcome")
        if job["status"] != "in_progress" or producer["status"] != "in_progress":
            raise ValueError("Local storage requires a running job")
        if execution.get("status") == "completed" and execution.get("conclusion") != build_outcome:
            raise ValueError("Execution step outcome mismatch")
        execution_outcome = build_outcome
        conclusion = "failure" if build_outcome == "skipped" else build_outcome
        completed_at = execution.get("completed_at") or datetime.now(UTC).isoformat()
    else:
        if job["status"] != "completed":
            raise ValueError("Build job is not complete")
        conclusion = job["conclusion"]
        completed_at = job["completed_at"]
        if combined:
            outcome = execution.get("conclusion")
            if outcome in ("success", "failure", "cancelled"):
                execution_outcome = outcome
                conclusion = outcome
                completed_at = execution.get("completed_at") or completed_at
            elif outcome == "skipped":
                execution_outcome = outcome
                if conclusion not in ("cancelled", "timed_out"):
                    conclusion = "failure"
    return {
        **producer,
        "controller_sha": producer.get("controller_sha", producer["head_sha"]),
        "build_job_id": job["id"],
        "execution_outcome": execution_outcome,
        "status": "completed",
        "conclusion": conclusion,
        "updated_at": completed_at,
    }


def build_record(source: Path, producer: dict, repository: str) -> dict | None:
    """Check job.json or run.json against the GitHub run and manifest.json."""
    if not (source / "manifest.json").exists():
        return None
    retained = RetainedReport.read(source)
    manifest = retained.manifest()
    evidence, metadata = retained.data, retained.metadata
    native = retained.native
    if (
        metadata.get("repository") != repository
        or metadata.get("run_id") != str(producer["id"])
        or metadata.get("run_attempt") != str(producer["run_attempt"])
        or metadata.get("event") != producer["event"]
        or not re.fullmatch(r"[0-9a-f]{40}", (metadata.get("revision") or ""))
    ):
        raise ValueError("Run history provenance mismatch")
    if producer["event"] != "pull_request" and metadata["revision"] != producer["head_sha"]:
        raise ValueError("Run history source mismatch")
    if (
        producer["event"] == "pull_request"
        and metadata.get("pr_head", producer["head_sha"]) != producer["head_sha"]
    ):
        raise ValueError("Run history PR head mismatch")
    files = manifest["files"]
    counts_name = "reports/test-counts.json"
    if counts_name in files and fingerprint(safe_file(source, counts_name)) != files[counts_name]:
        raise ValueError("Run history checksum mismatch")
    if "requested_pr" in producer and (
        not native
        or metadata.get("pr") != (producer["requested_pr"] or None)
        or metadata.get("ref") != f"refs/heads/{producer['head_branch']}"
    ):
        raise ValueError("Trusted source request mismatch")
    if native:
        record = {"revision": metadata["revision"], **compact_job(evidence)}
        outcome = producer.get("execution_outcome")
        passed = record["exit_code"] == 0
        if (outcome is not None and passed != (outcome == "success")) or (
            producer["conclusion"] == "success" and not passed
        ):
            raise ValueError("Build outcome mismatch")
        pr = evidence.get("pr")
        if pr is not None:
            if type(pr) is not int or pr < 1:
                raise ValueError("Invalid recorded PR number")
            record["pr"] = pr
        request = evidence.get("request_file")
        if request is not None:
            # This is the filename written by the original job, not a file to run.
            # Check its format without requiring it to exist in today's checkout.
            if (
                not isinstance(request, str)
                or not re.fullmatch(r"[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*\.yml", request)
                or any(part in (".", "..") for part in request.split("/"))
            ):
                raise ValueError("Invalid recorded request file")
            record["request_file"] = request
        if evidence.get("selection") is not None and request is None:
            record["request_mode"] = "selection"
        return record
    counts = read_json(source, counts_name) if counts_name in files else None
    return {"revision": metadata["revision"], **compact_build(evidence, counts)}


def prepare_run(
    repository: str, run: int, attempt: int, *, prepared_publication: dict | None = None
) -> dict:
    """Read the saved report artifact, or use the supplied checked publication data.

    Keep the GitHub run result even if the report is missing.
    Raise an error if the report fails validation.
    """
    if prepared_publication is not None:
        producer = read_run(repository, run, attempt)
        public = prepared_publication
        if (
            public["repository"] != repository
            or public["run_id"] != run
            or public["attempt"] != attempt
            or public["run_number"] != producer["run_number"]
            or producer["conclusion"] != "success"
            or (producer["event"] != "pull_request" and public["revision"] != producer["head_sha"])
        ):
            raise ValueError("Prepared publication does not identify this attempt")
        return native_record(
            producer, repository, {"revision": public["revision"], **public["build"]}
        )
    with TemporaryDirectory() as directory:
        source = Path(directory)
        transfers = []
        producer = read_run(repository, run, attempt, source=source, transfers=transfers)
        evidence = AttemptEvidence.read(
            source, producer, repository, transfer=transfers[0] if transfers else None
        )
    if evidence.error is not None:
        raise ValueError(evidence.error)
    return evidence.record


@dataclass(frozen=True)
class AttemptEvidence:
    """The checked build record and report download, including any validation error."""

    transfer: dict | None
    record: dict
    error: str | None = None

    @classmethod
    def read(
        cls,
        source: Path,
        producer: dict,
        repository: str,
        *,
        local: bool = False,
        transfer: dict | None = None,
    ) -> Self:
        """Check the local or retained report without changing the native build result.

        Implements hosted-publication-04.

        Reuse an existing report download. Never download when reading local output.
        """
        try:
            if not local and transfer is None:
                transfer = download_group(
                    repository,
                    producer["id"],
                    producer["run_attempt"],
                    "report",
                    source,
                    required=False,
                )
            build = (
                build_record(source, producer, repository)
                if local or transfer is not None
                else None
            )
            return cls(transfer, native_record(producer, repository, build))
        except (
            OSError,
            ValueError,
            KeyError,
            TypeError,
            BadZipFile,
            subprocess.CalledProcessError,
        ) as exc:
            return cls(
                transfer,
                native_record(producer, repository, evidence_invalid=True),
                str(exc),
            )
