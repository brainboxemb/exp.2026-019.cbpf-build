"""
---
kind: implementation
component: run-record
purpose: >-
  Check the job report and GitHub run data, then select the fields written to record.json.
  Include the commit SHA, workflows, timings and test counts when available.
context:
  architecture: ci/docs/architecture/publication.md
---
"""

import math
import re
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from ..reporting.build_trigger import normalize_trigger
from ..reporting.test_results import valid_test_counts, valid_test_suites
from .artifact_download import download_group
from .evidence import read_json
from .workflow_evidence import validate_workflow_results

# Task names used in older run.json reports.
LEGACY_TASKS = ("ci-build", "ci-unit", "ci-bdd", "library-build", "library-test", "docs-build")


def timestamp(value: str) -> datetime:
    """Parse an ISO timestamp and reject it if the time zone is missing."""
    result = datetime.fromisoformat(value)
    if result.tzinfo is None:
        raise ValueError("Timestamp must include a time zone")
    return result


def durations(values: dict) -> dict:
    """Keep known timing fields and reject negative or nonfinite values."""
    result = {}
    for key in ("planning", "setup", "execution", "total"):
        value = values.get(key)
        if value is not None:
            if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
                raise ValueError("Invalid recorded duration")
            result[key] = value
    return result


def test_counts(value: dict) -> list[dict]:
    """Check the test suite names, result labels and counts in an older report."""
    allowed = {"ci-unit", "ci-bdd", "library-test"}
    states = {"passed", "failed", "blocked", "not selected", "report unavailable", "missing result"}
    records = []
    for row in value["suites"]:
        task = row["task"]
        counts = row["counts"]
        if task not in allowed or row["evidence"] not in states:
            raise ValueError("Invalid test suite evidence")
        if counts is not None and not valid_test_counts(counts):
            raise ValueError("Invalid test counts")
        allowed.remove(task)
        records.append({"task": task, "evidence": row["evidence"], "counts": counts})
    if allowed:
        raise ValueError("Incomplete test summary")
    return records


def compact_build(evidence: dict, counts: dict | None) -> dict:
    """Extract task results, timings and test counts from the older report."""
    known = set(LEGACY_TASKS)
    tasks = []
    for row in evidence["results"]:
        task, state = row["task"], row["status"]
        if task not in known or state not in ("passed", "failed", "blocked"):
            raise ValueError("Invalid recorded task")
        known.remove(task)
        duration = durations({"total": row["duration_s"]})["total"]
        tasks.append({"task": task, "status": state, "duration_s": duration})
    return {
        "tasks": tasks,
        "timing_s": durations(evidence["timing_s"]),
        "tests": test_counts(counts) if counts is not None else None,
    }


def compact_job(evidence: dict) -> dict:
    """Check job.json and extract workflow results, timings and test counts."""
    names = evidence["workflows"]
    code = evidence["exit_code"]
    if (
        evidence.get("engine") != "woodpecker"
        or evidence.get("schema_version") != 1
        or not isinstance(names, list)
        or any(not isinstance(n, str) or not re.fullmatch(r"[a-z][a-z0-9-]*", n) for n in names)
        or len(names) != len(set(names))
        or (code is not None and type(code) is not int)
        or type(evidence.get("passed")) is not bool
        or evidence["passed"] != (code == 0)
        or (code == 0 and not names)
    ):
        raise ValueError("Invalid job evidence")
    counts = evidence.get("test_counts")
    if counts is not None and not valid_test_counts(counts):
        raise ValueError("Invalid job test counts")
    suite_data = {}
    if "test_suites" in evidence:
        suites = evidence["test_suites"]
        if not valid_test_suites(suites, counts):
            raise ValueError("Invalid job test-suite counts")
        suite_data = {"test_suites": suites}
    workflow_data = {}
    if "workflow_evidence_error" in evidence:
        raise ValueError("Invalid workflow evidence")
    if "workflow_results" in evidence:
        parameters = evidence.get("parameters")
        if not isinstance(parameters, dict) or any(
            not isinstance(key, str) or not isinstance(value, str)
            for key, value in parameters.items()
        ):
            raise ValueError("Invalid workflow parameters")
        results = validate_workflow_results(names, evidence["workflow_results"])
        if code == 0 and any(result["exit_code"] != 0 for result in results.values()):
            raise ValueError("Workflow result contradicts successful job")
        workflow_data = {"workflow_results": results, "parameters": parameters}
    trigger = normalize_trigger(evidence.get("build_trigger"))
    return {
        "engine": "woodpecker",
        "workflows": names,
        **({"build_trigger": trigger} if trigger is not None else {}),
        "exit_code": code,
        "timing_s": durations(
            {"execution": evidence.get("duration_s"), "total": evidence.get("total_s")}
        ),
        "tests": counts,
        **suite_data,
        **workflow_data,
    }


def native_record(
    producer: dict, repository: str, build: dict | None = None, *, evidence_invalid: bool = False
) -> dict:
    """Create record.json data for a completed run, whether it passed or failed.

    Keep the GitHub result. Use null when the job report is missing instead of
    reporting zero tests or assuming the build passed.
    """
    if (
        producer["status"] != "completed"
        or producer["repository"]["full_name"] != repository
        or producer["head_repository"]["full_name"] != repository
        or producer["path"] != ".github/workflows/ci.yml"
        or producer["event"] not in ("push", "pull_request", "workflow_dispatch")
    ):
        raise ValueError("Expected completed CI attempt")
    if any(
        type(producer[key]) is not int or producer[key] < 1
        for key in ("id", "run_attempt", "run_number")
    ):
        raise ValueError("Invalid attempt identity")
    if not re.fullmatch(r"[0-9a-f]{40}", producer["head_sha"]):
        raise ValueError("Invalid source SHA")
    if evidence_invalid and build is not None:
        raise ValueError("Invalid evidence cannot supply verified build results")
    created = producer.get("created_at")
    if created is not None:
        timestamp(created)
    start = producer.get("run_started_at")
    end = timestamp(producer["updated_at"])
    if start is not None and end < timestamp(start):
        raise ValueError("Invalid attempt time")
    conclusion = producer["conclusion"]
    if conclusion not in (
        "success",
        "failure",
        "cancelled",
        "skipped",
        "timed_out",
        "action_required",
        "neutral",
        "stale",
        "startup_failure",
    ):
        raise ValueError("Invalid native conclusion")
    return {
        **{
            key: producer[key]
            for key in ("controller_sha", "build_job_id", "requested_pr")
            if key in producer
        },
        "schema_version": 1,
        "repository": repository,
        "run_id": producer["id"],
        "attempt": producer["run_attempt"],
        "run_number": producer["run_number"],
        "event": producer["event"],
        "head_sha": producer["head_sha"],
        "head_branch": producer.get("head_branch"),
        "created_at": created,
        "url": f"https://github.com/{repository}/actions/runs/{producer['id']}/attempts/{producer['run_attempt']}",
        "conclusion": conclusion,
        "run_started_at": start,
        "updated_at": producer["updated_at"],
        "build_evidence": "invalid"
        if evidence_invalid
        else ("verified" if build is not None else "unavailable"),
        "build": build,
    }


def requested_source(
    producer: dict,
    repository: str,
    *,
    source: Path | None = None,
    transfers: list[dict] | None = None,
) -> dict:
    """Read the requested source SHA and branch from the saved CI request.

    During the build, read reports/request.json from the local output.
    When restoring a run, reuse or download its report artifact. Read the run
    title only for older workflows that predate request.json.
    """
    if (
        producer.get("head_branch") != "commands"
        or producer.get("path") != ".github/workflows/ci.yml"
    ):
        return producer
    if (
        producer["event"] != "workflow_dispatch"
        or producer["repository"]["full_name"] != repository
        or producer["head_repository"]["full_name"] != repository
        or not re.fullmatch(r"[0-9a-f]{40}", producer["head_sha"])
    ):
        raise ValueError("Invalid trusted controller identity")
    match = re.fullmatch(
        r"CI source ([0-9a-f]{40}) ([^\s]+) (0|[1-9][0-9]*)", producer.get("display_title", "")
    )
    if source is not None and (source / "reports/request.json").is_file():
        request = read_json(source, "reports/request.json")
    elif match is not None:
        revision, branch, pr = match.groups()
        request = {
            "repository": repository,
            "run_id": producer["id"],
            "attempt": producer["run_attempt"],
            "controller_sha": producer["head_sha"],
            "head_sha": revision,
            "head_branch": branch,
            "requested_pr": int(pr),
        }
    elif source is not None:
        if transfers is None:
            raise ValueError("Missing local source request")
        transfer = download_group(
            repository, producer["id"], producer["run_attempt"], "report", source
        )
        transfers.append(transfer)
        request = read_json(source, "reports/request.json")
    else:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            download_group(repository, producer["id"], producer["run_attempt"], "report", root)
            request = read_json(root, "reports/request.json")
    revision, branch, pr = (
        request["head_sha"],
        request["head_branch"],
        request["requested_pr"],
    )
    if (
        request["repository"] != repository
        or type(request["run_id"]) is not int
        or request["run_id"] != producer["id"]
        or type(request["attempt"]) is not int
        or request["attempt"] != producer["run_attempt"]
        or request["controller_sha"] != producer["head_sha"]
        or not isinstance(revision, str)
        or not re.fullmatch(r"[0-9a-f]{40}", revision)
        or not isinstance(branch, str)
        or not re.fullmatch(r"[^\s]+", branch)
        or type(pr) is not int
        or pr < 0
        or (pr == 0 and branch != "dev")
        or branch == "commands"
    ):
        raise ValueError("Invalid trusted source request")
    return {
        **producer,
        "controller_sha": producer["head_sha"],
        "head_sha": revision,
        "head_branch": branch,
        "requested_pr": pr,
    }
