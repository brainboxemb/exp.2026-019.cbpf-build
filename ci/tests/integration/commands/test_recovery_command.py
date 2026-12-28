"""
---
kind: tests
component: command-integration
purpose: Recover build output into Git and request website publication independently.
tests: [ci/ci_tools/cli.py, ci/ci_tools/application/application.py, ci/ci_tools/commands/dispatcher.py]
context:
  architecture: ci/docs/architecture/execution.md
---
"""

# Run the real CLI and application with the shared mock CI environment.
# Git operations use a temporary local repository; GitHub and Woodpecker are simulated.

import json


def test_store_and_publish_are_independent_commands(mock_ci):
    """commands-04, commands-06: Recover retained output and request Pages separately.

    Scenario:
    - Run one DEV job with a simulated native test result, then partition its real
      output into report and diagnostics ZIP artifacts.
    - Submit /ci build store 42 1 using simulated GitHub metadata and ZIP downloads.
    - Expect verified build/dev output with its test report, no new native run, and
      no change to source or Pages refs.
    - Submit /ci publish 42 1; expect a separate publication workflow request and
      no rewrite of the stored build.
    """
    output = mock_ci.build()
    mock_ci.retain_artifacts(output)
    repo, rev = mock_ci.repository, mock_ci.revision
    mock_ci.expect_gh("auth", "setup-git")
    mock_ci.expect_gh(
        "api", f"repos/{repo}/actions/runs/42/attempts/1", response=mock_ci.completed_run()
    )
    mock_ci.expect_gh("api", f"repos/{repo}/git/ref/heads/dev", response={"object": {"sha": rev}})
    before = mock_ci.refs().splitlines()
    result = mock_ci.submit("/ci build store 42 1")["result"]
    assert set(result["snapshots"]) == {"build/dev"}
    record = json.loads(mock_ci.git(mock_ci.remote, "show", "build/dev:record.json"))
    assert record["run_id"] == 42 and record["head_sha"] == rev
    assert record["build_evidence"] == record["output_evidence"] == "verified"
    assert record["build"]["tests"]["passed"] == 1
    assert record["build"]["test_suites"] == {"ci-unit": record["build"]["tests"]}
    assert "example" in mock_ci.git(
        mock_ci.remote, "show", "build/dev:output/ci-pytest/tests/ci-unit.xml"
    )
    assert [
        line for line in mock_ci.refs().splitlines() if not line.startswith("build/dev ")
    ] == before
    before_publish = mock_ci.refs()
    dispatch = mock_ci.expect_dispatch(
        "publication.yml", "main", {"operation": "publish", "run": "42", "attempt": "1"}
    )
    result = mock_ci.submit("/ci publish 42 1")["result"]
    assert result == {"run_id": 42, "attempt": 1, "state": "requested"}
    assert mock_ci.gh_calls.count(dispatch) == 1
    assert mock_ci.refs() == before_publish
    assert len(mock_ci.native_calls) == 1
