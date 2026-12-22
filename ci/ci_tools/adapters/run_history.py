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
from datetime import datetime, timedelta, timezone
from time import perf_counter
from urllib.parse import quote
from zipfile import BadZipFile
from pathlib import Path
from tempfile import TemporaryDirectory

from .artifact_download import download_group
from .github import gh_json
from .cleanup import pages
from .snapshot import update_snapshot
from .snapshot_content import apply_run_attempt
from .publication import _json, _safe_file, read_evidence
from ..planning.run_record import compact_build, compact_job, native_record, timestamp
from ..planning.storage import run_branch
from ..reporting.artifacts import fingerprint


def read_run(repository: str, run: int, attempt: int) -> dict:
    """Read exactly one native completed CI attempt, successful or not."""
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
        raise ValueError("Expected OWNER/REPO")
    if any(type(n) is not int or n < 1 for n in (run, attempt)):
        raise ValueError("Invalid run or attempt")
    producer = gh_json("api", f"repos/{repository}/actions/runs/{run}/attempts/{attempt}")
    if producer["id"] != run or producer["run_attempt"] != attempt:
        raise ValueError("Native attempt mismatch")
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


def write_run_record(repository: str, record: dict) -> str:
    """Write one attempt and reload once on a concurrent leased ref update.

    Implements hosted-publication-01.

    The native identity is immutable. A retry reloads only the same ref and
    rechecks its record identity before applying the same validated evidence.
    """
    branch = run_branch(record["run_id"], record["attempt"])
    remote = f"https://github.com/{repository}.git"
    if record["repository"] != repository:
        raise ValueError("Run record repository mismatch")
    for retry in range(2):
        try:
            return update_snapshot(remote, branch, lambda root: apply_run_attempt(root, record))
        except subprocess.CalledProcessError:
            if retry:
                raise
    raise AssertionError("Unreachable")


def record_attempt(repository: str, run: int, attempt: int, *,
                   cutoff: datetime | None = None) -> dict:
    """Recover one exact native CI attempt without publishing products.

    Implements hosted-publication-01.
    Implements hosted-publication-02.
    """
    producer = read_run(repository, run, attempt)
    branch = run_branch(run, attempt)
    result = {"run_id": run, "attempt": attempt, "branch": branch}
    if cutoff is not None and timestamp(producer["updated_at"]) < cutoff:
        return {**result, "status": "expired"}
    with TemporaryDirectory() as directory:
        transfer, record, error = read_attempt_evidence(Path(directory), producer, repository)
    sha = write_run_record(repository, record)
    result.update(status="failed" if error is not None else "success", sha=sha,
                  conclusion=record["conclusion"], observed_evidence=record["build_evidence"],
                  artifact=transfer)
    if error is not None:
        result["error"] = error
    return result


def _recent_runs(repository: str, cutoff: datetime):
    # The date-filtered native API returns at most 1,000 matches. Do not silently
    # claim a complete reconciliation when that inventory cannot be enumerated.
    query = quote(">=" + cutoff.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"), safe="")
    endpoint = f"repos/{repository}/actions/workflows/ci.yml/runs?created={query}&per_page=100"
    page = 1
    while True:
        response = gh_json("api", f"{endpoint}&page={page}")
        batch = response["workflow_runs"]
        if response["total_count"] > 1000:
            raise ValueError("Recent CI inventory exceeds GitHub's 1000-run query limit")
        if not isinstance(batch, list) or len(batch) > 100:
            raise ValueError("Invalid CI run inventory")
        yield from batch
        if len(batch) < 100:
            return
        page += 1


def sync_recent(repository: str, *, now: datetime | None = None) -> dict:
    """Recover up to 20 missing attempts from the recent native CI inventory.

    Implements hosted-publication-02.

    Existing refs are compared by name only, not fetched. Earlier attempts
    of a retried run are considered even while its newest attempt is active.
    """
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
        raise ValueError("Expected OWNER/REPO")
    start = perf_counter()
    cutoff = (now or datetime.now(timezone.utc)) - timedelta(days=30)
    result = {"repository": repository, "operation": "sync", "records": [],
              "errors": [], "remaining": 0, "snapshots": {}, "artifacts": [],
              "pages_state": "not requested", "status": "failed"}
    try:
        existing = {b["name"] for b in pages(f"repos/{repository}/branches")}
        candidates = set()
        for run in _recent_runs(repository, cutoff):
            if (run["path"] != ".github/workflows/ci.yml"
                    or run["repository"]["full_name"] != repository
                    or (run.get("head_repository") or {}).get("full_name") != repository
                    or run["event"] not in ("push", "pull_request", "workflow_dispatch")):
                continue
            latest = run["run_attempt"]
            run_branch(run["id"], latest)
            last = latest if run["status"] == "completed" else latest - 1
            for attempt in range(1, last + 1):
                if run_branch(run["id"], attempt) not in existing:
                    candidates.add((run["id"], attempt))
        ordered = sorted(candidates, reverse=True)
        result["remaining"] = max(0, len(ordered) - 20)
        for run, attempt in ordered[:20]:
            try:
                entry = record_attempt(repository, run, attempt, cutoff=cutoff)
                result["records"].append(entry)
                if "sha" in entry:
                    result["snapshots"][entry["branch"]] = {"sha": entry["sha"]}
                if entry.get("artifact") is not None:
                    result["artifacts"].append(entry["artifact"])
                if entry["status"] == "failed":
                    result["errors"].append(f"{run}-{attempt}: {entry['error']}")
            except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as exc:
                result["errors"].append(f"{run}-{attempt}: {exc}")
        result["status"] = "failed" if result["errors"] else "success"
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as exc:
        result["errors"].append(str(exc))
    result["duration_s"] = perf_counter() - start
    return result
