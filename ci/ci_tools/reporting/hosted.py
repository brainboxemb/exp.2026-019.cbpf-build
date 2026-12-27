"""
---
kind: implementation
component: hosted
purpose: >-
  Read job and step start/end times from GitHub Actions and calculate durations.
  Leave missing times empty; the first job start does not measure runner queue time.
context:
  architecture: ci/docs/architecture/execution.md
  requirements: ci/docs/design/hosted.yml
---
"""

import argparse
import json
import subprocess
from datetime import datetime
from pathlib import Path

from ..documentation.header import module_purpose
from ..repository.github import gh_json
from ..storage.run_record import requested_source


def elapsed(start: str | None, end: str | None) -> float | None:
    """Calculate elapsed seconds, or return None if either timestamp is missing."""
    if not start or not end:
        return None
    seconds = (datetime.fromisoformat(end) - datetime.fromisoformat(start)).total_seconds()
    if seconds < 0:
        raise ValueError("Invalid timestamp order")
    return seconds


def interval(record: dict) -> dict:
    """Return the start time, end time and elapsed seconds."""
    start, end = record.get("started_at"), record.get("completed_at")
    return {"started_at": start, "completed_at": end, "duration_s": elapsed(start, end)}


class RunTiming:
    """Read the elapsed time of one GitHub Actions run attempt."""

    def __init__(self, repository: str, run_id: int, attempt: int | None = None) -> None:
        self.repository = repository
        self.run_id = run_id
        self.attempt = attempt

    def _jobs(self, base: str) -> list[dict]:
        jobs = []
        page = 1
        while True:
            response = gh_json("api", f"{base}/jobs?per_page=100&page={page}")
            batch = response["jobs"]
            jobs.extend(batch)
            if len(jobs) >= response["total_count"]:
                return jobs
            if not batch:
                raise ValueError("Incomplete job response")
            page += 1

    def read(self) -> dict:
        """Read completed job and step timestamps without starting any workflow.

        Implements hosted-01.

        The time until the first job starts includes more than runner queue
        time. Jobs can overlap.
        """
        base = f"repos/{self.repository}/actions/runs/{self.run_id}"
        attempt = self.attempt
        if attempt is None:
            attempt = gh_json("api", base)["run_attempt"]
        base += f"/attempts/{attempt}"
        run = gh_json("api", base)
        if run["status"] != "completed":
            raise ValueError("Timing collection requires a completed attempt")
        jobs = self._jobs(base)
        return self._report(attempt, run, jobs)

    def _report(self, attempt: int, run: dict, jobs: list[dict]) -> dict:
        source = requested_source(run, self.repository)
        starts = [job["started_at"] for job in jobs if job.get("started_at")]
        ends = [job["completed_at"] for job in jobs if job.get("completed_at")]
        first = min(starts, default=None)
        last = max(ends, default=None)
        started = run.get("run_started_at")
        return {
            "repository": self.repository,
            "run_id": self.run_id,
            "attempt": attempt,
            "revision": source["head_sha"],
            "event": run["event"],
            **(
                {"controller_revision": source["controller_sha"]}
                if "controller_sha" in source
                else {}
            ),
            "conclusion": run["conclusion"],
            "url": run["html_url"],
            "created_at": run.get("created_at"),
            "run_started_at": started,
            "first_job_started_at": first,
            "last_job_completed_at": last,
            "attempt_to_first_job_s": elapsed(started, first),
            "attempt_to_last_job_s": elapsed(started, last) if len(ends) == len(jobs) else None,
            "jobs": [self._job_report(job) for job in jobs],
        }

    @staticmethod
    def _job_report(job: dict) -> dict:
        return {
            "id": job["id"],
            "name": job["name"],
            "conclusion": job.get("conclusion"),
            **interval(job),
            "steps": [
                {
                    "name": step["name"],
                    "number": step["number"],
                    "conclusion": step.get("conclusion"),
                    **interval(step),
                }
                for step in job.get("steps", [])
            ],
        }


def collect(repository: str, run_id: int, attempt: int | None = None) -> dict:
    """Read timing for the requested completed run attempt."""
    return RunTiming(repository, run_id, attempt).read()


def timing_cli(argv: list[str]) -> int:
    """Read and save GitHub Actions timings without starting a workflow."""
    parser = argparse.ArgumentParser(
        description=module_purpose(__doc__), prog="python -m ci timing"
    )
    parser.add_argument("run_id", type=int)
    parser.add_argument("--repo", required=True, metavar="OWNER/REPO")
    parser.add_argument("--attempt", type=int)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    if args.run_id < 1 or (args.attempt is not None and args.attempt < 1):
        parser.error("Run and attempt numbers must be positive.")
    try:
        report = collect(args.repo, args.run_id, args.attempt)
        output = (
            args.output or Path("build/timing") / f"hosted-{args.run_id}-{report['attempt']}.json"
        )
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    except (ValueError, KeyError, OSError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"Timing collection failed: {exc}\n")
    print(output)
    return 0
