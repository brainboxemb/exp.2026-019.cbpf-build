"""Prepare compact history from one completed native CI attempt.

---
kind: implementation
component: run-history
purpose: "Prepare compact history from one completed native CI attempt."
context:
  architecture: ci/docs/architecture/publication.md
  requirements: ci/docs/requirements/hosted-publication.yml
---
"""

import re
import subprocess
from zipfile import BadZipFile
from pathlib import Path
from tempfile import TemporaryDirectory

from .artifact_download import download_group
from .github import gh_json
from .publication import _json, _safe_file, read_evidence
from ..planning.run_record import compact_build, compact_job, native_record
from ..reporting.artifacts import fingerprint


def read_run(repository: str, run: int, attempt: int, *, build_job: bool = False) -> dict:
    """Read exactly one native completed CI attempt, successful or not."""
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
        raise ValueError("Expected OWNER/REPO")
    if any(type(n) is not int or n < 1 for n in (run, attempt)):
        raise ValueError("Invalid run or attempt")
    producer = gh_json("api", f"repos/{repository}/actions/runs/{run}/attempts/{attempt}")
    if producer["id"] != run or producer["run_attempt"] != attempt:
        raise ValueError("Native attempt mismatch")
    # A trusted controller's native head is the controller, not the selected
    # source. The run title is set by the trusted workflow before source executes.
    if producer.get("head_branch") == "commands":
        if (producer["event"] != "workflow_dispatch"
                or producer["path"] != ".github/workflows/ci.yml"
                or producer["repository"]["full_name"] != repository
                or producer["head_repository"]["full_name"] != repository):
            raise ValueError("Invalid trusted controller identity")
        match = re.fullmatch(r"CI source ([0-9a-f]{40}) ([^\\s]+) (0|[1-9][0-9]*)",
                             producer.get("display_title", ""))
        if match is None:
            raise ValueError("Missing trusted source request")
        revision, branch, pr = match.groups()
        if (int(pr) == 0 and branch != "dev") or branch == "commands":
            raise ValueError("Invalid trusted source target")
        producer = {**producer, "controller_sha": producer["head_sha"],
                    "head_sha": revision, "head_branch": branch, "requested_pr": int(pr)}
        build_job = True
    if build_job:
        if (not re.fullmatch(r"[0-9a-f]{40}", producer.get("controller_sha", producer["head_sha"]))
                or (not producer.get("controller_sha") and producer.get("head_branch") != "main")):
            raise ValueError("Invalid build controller revision or ref")
        if producer["path"] != ".github/workflows/ci.yml" or producer["event"] not in ("push", "workflow_dispatch"):
            raise ValueError("Expected trusted build controller")
        response = gh_json("api", f"repos/{repository}/actions/runs/{run}/attempts/{attempt}/jobs?per_page=100")
        jobs = response["jobs"]
        selected = [j for j in jobs if j["name"] in ("Build and test", "Build verification")]
        if response["total_count"] != len(jobs) or len(selected) != 1:
            raise ValueError("Expected one native build job")
        job = selected[0]
        if (job["status"] != "completed" or job["run_id"] != run
                or job["run_attempt"] != attempt or type(job["id"]) is not int):
            raise ValueError("Build job is not complete")
        producer = {**producer, "controller_sha": producer.get("controller_sha", producer["head_sha"]),
                    "build_job_id": job["id"], "status": "completed", "conclusion": job["conclusion"],
                    "updated_at": job["completed_at"]}
    native_record(producer, repository)
    return producer


def build_record(source: Path, producer: dict, repository: str) -> dict | None:
    """Verify compact report evidence; early failures may have no build record."""
    if not (source / "manifest.json").exists():
        return None
    manifest = _json(source, "manifest.json")
    name, evidence, metadata = read_evidence(source)
    native = name == "job.json"
    if (manifest["schema_version"] != (2 if native else 1) or manifest["producer"] != metadata
            or manifest["passed"] != evidence["passed"]
            or metadata.get("repository") != repository
            or metadata.get("run_id") != str(producer["id"])
            or metadata.get("run_attempt") != str(producer["run_attempt"])
            or metadata.get("event") != producer["event"]
            or not re.fullmatch(r"[0-9a-f]{40}", (metadata.get("revision") or ""))):
        raise ValueError("Run history provenance mismatch")
    if producer["event"] != "pull_request" and metadata["revision"] != producer["head_sha"]:
        raise ValueError("Run history source mismatch")
    if producer["event"] == "pull_request" and metadata.get("pr_head", producer["head_sha"]) != producer["head_sha"]:
        raise ValueError("Run history PR head mismatch")
    files = manifest["files"]
    selected = [name]
    if "reports/test-counts.json" in files:
        selected.append("reports/test-counts.json")
    for name in selected:
        if fingerprint(_safe_file(source, name)) != files.get(name):
            raise ValueError("Run history checksum mismatch")
    if "requested_pr" in producer and (not native or metadata.get("pr") != (producer["requested_pr"] or None)
                                      or metadata.get("ref") != f"refs/heads/{producer['head_branch']}"):
        raise ValueError("Trusted source request mismatch")
    if native:
        record = {"revision": metadata["revision"], **compact_job(evidence)}
        pr = evidence.get("pr")
        if pr is not None:
            if type(pr) is not int or pr < 1:
                raise ValueError("Invalid recorded PR number")
            record["pr"] = pr
        request = evidence.get("request_file")
        if request is not None:
            if request not in ("job.yml", "ci/main-job.yml", "ci/jobs/pr.yml", "ci/jobs/dev.yml",
                               "ci/jobs/main.yml", "job.pr.yml", "job.dev.yml"):
                raise ValueError("Invalid recorded request file")
            record["request_file"] = request
        return record
    counts = _json(source, selected[1]) if len(selected) == 2 else None
    return {"revision": metadata["revision"], **compact_build(evidence, counts)}


def prepare_run(repository: str, run: int, attempt: int,
                *, prepared_publication: dict | None = None) -> dict:
    """Download only the report, or reuse an already validated publication.

    Native conclusion is preserved even if report evidence is unavailable.
    A corrupt report fails rather than being recorded as verified.
    """
    producer = read_run(repository, run, attempt)
    if prepared_publication is not None:
        public = prepared_publication
        if (public["repository"] != repository or public["run_id"] != run
                or public["attempt"] != attempt or public["run_number"] != producer["run_number"]
                or producer["conclusion"] != "success"
                or (producer["event"] != "pull_request" and public["revision"] != producer["head_sha"])):
            raise ValueError("Prepared publication does not identify this attempt")
        return native_record(producer, repository,
                             {"revision": public["revision"], **public["build"]})
    with TemporaryDirectory() as directory:
        _, record, error = read_attempt_evidence(Path(directory), producer, repository)
    if error is not None:
        raise ValueError(error)
    return record


def read_attempt_evidence(source: Path, producer: dict, repository: str) -> tuple[dict | None, dict, str | None]:
    """Read only the report group; preserve native outcome even if evidence is invalid.

    Implements hosted-publication-04.
    """
    transfer = None
    try:
        transfer = download_group(repository, producer["id"], producer["run_attempt"],
                                  "report", source, required=False)
        build = build_record(source, producer, repository) if transfer is not None else None
        return transfer, native_record(producer, repository, build), None
    except (OSError, ValueError, KeyError, TypeError, BadZipFile, subprocess.CalledProcessError) as exc:
        return transfer, native_record(producer, repository, evidence_invalid=True), str(exc)


