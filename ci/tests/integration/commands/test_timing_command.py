"""
---
kind: tests
component: command-integration
purpose: Read recorded GitHub run durations through the remote CLI.
tests: [ci/ci_tools/cli.py, ci/ci_tools/application/application.py, ci/ci_tools/commands/dispatcher.py]
context:
  architecture: ci/docs/architecture/execution.md
---
"""

# Run the real CLI and application with the shared mock CI environment.
# Git operations use a temporary local repository; GitHub and Woodpecker are simulated.


def test_timing_command(mock_ci):
    """uc02-03, sys05-06, sys05-07: Read elapsed times from a simulated completed GitHub attempt.

    Scenario:
    - Supply run 42/1 with a job from 10:00:05 to 10:00:20 UTC.
    - Submit /ci timing 42 1 through the remote CLI.
    - Expect the exact attempt and job duration of 15 seconds in command.json.
    - No workflow is started and no Git ref changes.
    """
    base = f"repos/{mock_ci.repository}/actions/runs/42/attempts/1"
    mock_ci.expect_gh("api", base, response=mock_ci.completed_run())
    mock_ci.expect_gh(
        "api",
        base + "/jobs?per_page=100&page=1",
        response={
            "total_count": 1,
            "jobs": [
                {
                    "id": 7,
                    "name": "Build",
                    "conclusion": "success",
                    "started_at": "2026-01-01T10:00:05Z",
                    "completed_at": "2026-01-01T10:00:20Z",
                    "steps": [],
                }
            ],
        },
    )
    before = mock_ci.refs()
    result = mock_ci.submit("/ci timing 42 1")["result"]
    assert (result["run_id"], result["attempt"]) == (42, 1)
    assert result["jobs"][0]["duration_s"] == 15
    assert result["attempt_to_first_job_s"] == 5
    assert mock_ci.refs() == before and not mock_ci.native_calls
