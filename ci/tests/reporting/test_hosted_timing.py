"""
---
kind: tests
component: hosted
purpose: "Test the timing collector against mocked native GitHub API responses."
context:
  architecture: ci/docs/architecture/execution.md
  requirements: ci/docs/design/hosted.yml
---
"""

# Simulate the GitHub timing API with completed, incomplete and overlapping jobs.
# Check the requested run/attempt, measured durations, pagination and refusal
# of invalid timestamps. No actual hosted run is started.

from unittest.mock import patch

import pytest

from ci.ci_tools.reporting.hosted import RunTiming, collect, elapsed


def test_collect_exact_attempt_and_job_step_intervals():
    """sys05-07, hosted-01, sys05-08: Measure the requested attempt, job and step intervals from native timestamps.

    Scenario:
    - Mock run 42 with latest attempt 2, starting 20:01:00, one job from :07 to :20 and a Build
      step from :09 to :15 plus a skipped step.
    - Collect timing without specifying an attempt.
    - Expect a request for attempt 2, first/last job offsets 7/20 seconds, job duration 13 seconds,
      Build duration 6 seconds and no duration for the skipped step.
    """
    run = {
        "status": "completed",
        "head_sha": "rev",
        "event": "pull_request",
        "conclusion": "success",
        "html_url": "https://github.com/owner/repo/actions/runs/42",
        "created_at": "2026-12-20T20:00:00Z",
        "run_started_at": "2026-12-20T20:01:00Z",
    }
    job = {
        "id": 5,
        "name": "Build and test",
        "conclusion": "success",
        "started_at": "2026-12-20T20:01:07Z",
        "completed_at": "2026-12-20T20:01:20Z",
        "steps": [
            {
                "name": "Build",
                "number": 1,
                "conclusion": "success",
                "started_at": "2026-12-20T20:01:09Z",
                "completed_at": "2026-12-20T20:01:15Z",
            },
            {"name": "Skipped", "number": 2, "conclusion": "skipped"},
        ],
    }
    with patch(
        "ci.ci_tools.reporting.hosted.gh_json",
        side_effect=[{"run_attempt": 2}, run, {"total_count": 1, "jobs": [job]}],
    ) as api:
        result = collect("owner/repo", 42)
    assert api.call_args_list[1].args == ("api", "repos/owner/repo/actions/runs/42/attempts/2")
    assert result["attempt"] == 2
    assert result["attempt_to_first_job_s"] == 7
    assert result["attempt_to_last_job_s"] == 20
    assert result["jobs"][0]["duration_s"] == 13
    assert result["jobs"][0]["steps"][0]["duration_s"] == 6
    assert result["jobs"][0]["steps"][1]["duration_s"] is None


def test_incomplete_attempt_is_not_reported():
    """Refuse an incomplete attempt rather than reporting final timing.

    Scenario:
    - Mock GitHub run 42 attempt 1 with status in_progress.
    - Call collect for that attempt.
    - Expect ValueError about completion after reading run status, before reading jobs.
    """
    with (
        patch(
            "ci.ci_tools.reporting.hosted.gh_json", return_value={"status": "in_progress"}
        ) as api,
        pytest.raises(ValueError, match="completed"),
    ):
        collect("owner/repo", 42, 1)
    assert api.call_count == 1


def test_elapsed_rejects_reversed_timestamps():
    """Reject reversed timestamps rather than reporting a negative duration.

    Scenario:
    - Supply a start of 20:00:01Z and an end of 20:00:00Z.
    - Call elapsed.
    - Expect ValueError for timestamp order, rather than a negative duration.
    """
    with pytest.raises(ValueError, match="order"):
        elapsed("2026-12-20T20:00:01Z", "2026-12-20T20:00:00Z")


def test_timing_instances_keep_attempts_separate():
    """hosted-01: Resolve the latest attempt anew and keep explicit attempts fixed.

    Scenario:
    - Create a latest-attempt reader for owner/repo run 42 and a fixed attempt 1 reader for
      other/repo run 43.
    - Mock the latest attempts changing from 2 to 3; read latest, exact, latest.
    - Expect identities (owner/repo,42,2), (other/repo,43,1) and latest attempt 3, with requests to
      the matching attempt URLs.
    """
    run = {
        "status": "completed",
        "head_sha": "rev",
        "event": "push",
        "conclusion": "success",
        "html_url": "https://github.com/owner/repo/actions/runs/42",
    }
    empty = {"total_count": 0, "jobs": []}
    latest = RunTiming("owner/repo", 42)
    exact = RunTiming("other/repo", 43, 1)
    with patch(
        "ci.ci_tools.reporting.hosted.gh_json",
        side_effect=[
            {"run_attempt": 2},
            run,
            empty,
            run,
            empty,
            {"run_attempt": 3},
            run,
            empty,
        ],
    ) as api:
        first = latest.read()
        second = exact.read()
        third = latest.read()
    assert (first["repository"], first["run_id"], first["attempt"]) == ("owner/repo", 42, 2)
    assert (second["repository"], second["run_id"], second["attempt"]) == ("other/repo", 43, 1)
    assert third["attempt"] == 3
    assert api.call_args_list[3].args == ("api", "repos/other/repo/actions/runs/43/attempts/1")
    assert api.call_args_list[6].args == ("api", "repos/owner/repo/actions/runs/42/attempts/3")


def test_timing_multiple_pages_and_overlapping_jobs():
    """hosted-01, sys05-08: Read all pages and measure wall time without adding overlapping jobs.

    Scenario:
    - Mock two API job pages: A runs from second 5 to 15 and B from 8 to 20 after run start.
    - Read run 42 attempt 1.
    - Expect page 2 to be requested, first/last job offsets 5/20 seconds, and durations 10/12
      seconds, not their sum as wall time.
    """
    run = {
        "status": "completed",
        "head_sha": "rev",
        "event": "push",
        "conclusion": "success",
        "html_url": "https://github.com/owner/repo/actions/runs/42",
        "run_started_at": "2026-12-20T20:00:00Z",
    }
    first = {
        "id": 1,
        "name": "A",
        "started_at": "2026-12-20T20:00:05Z",
        "completed_at": "2026-12-20T20:00:15Z",
    }
    second = {
        "id": 2,
        "name": "B",
        "started_at": "2026-12-20T20:00:08Z",
        "completed_at": "2026-12-20T20:00:20Z",
    }
    with patch(
        "ci.ci_tools.reporting.hosted.gh_json",
        side_effect=[
            run,
            {"total_count": 2, "jobs": [first]},
            {"total_count": 2, "jobs": [second]},
        ],
    ) as api:
        result = RunTiming("owner/repo", 42, 1).read()
    assert api.call_args_list[-1].args[1].endswith("/jobs?per_page=100&page=2")
    assert result["attempt_to_first_job_s"] == 5
    assert result["attempt_to_last_job_s"] == 20
    assert [job["duration_s"] for job in result["jobs"]] == [10, 12]
