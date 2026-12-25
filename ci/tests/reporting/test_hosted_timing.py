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

from unittest.mock import patch

import pytest

from ci.ci_tools.reporting.hosted import collect, elapsed


def test_collect_exact_attempt_and_job_step_intervals():
    """sys05-07, hosted-01, sys05-08: Measure the requested attempt, job and step intervals from native timestamps."""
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
    """Refuse an incomplete attempt rather than reporting final timing."""
    with (
        patch(
            "ci.ci_tools.reporting.hosted.gh_json", return_value={"status": "in_progress"}
        ) as api,
        pytest.raises(ValueError, match="completed"),
    ):
        collect("owner/repo", 42, 1)
    assert api.call_count == 1


def test_elapsed_rejects_reversed_timestamps():
    """Reject reversed timestamps rather than reporting a negative duration."""
    with pytest.raises(ValueError, match="order"):
        elapsed("2026-12-20T20:00:01Z", "2026-12-20T20:00:00Z")
