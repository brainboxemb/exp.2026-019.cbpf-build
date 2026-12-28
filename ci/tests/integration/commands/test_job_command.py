"""
---
kind: tests
component: command-integration
purpose: Run owner build requests and verify the resulting local job output.
tests: [ci/ci_tools/cli.py, ci/ci_tools/application/application.py, ci/ci_tools/commands/dispatcher.py]
context:
  architecture: ci/docs/architecture/execution.md
---
"""

# Run the real CLI and application with the shared mock CI environment.
# Git operations use a temporary local repository; GitHub and Woodpecker are simulated.

import base64
import json

import pytest


@pytest.mark.parametrize(
    "target,branch,pr,mode,request_file,selection,workflow",
    [
        ("pr 1", "topic", 1, "job", ".ci/pr.yml", None, "ci-pytest"),
        ("dev", "dev", None, "job", ".ci/dev.yml", None, "ci-pytest"),
        ("main", "main", None, "main", ".ci/main.yml", None, "ci-pytest"),
        ("pr 1 custom", "topic", 1, "custom", "job.pr.yml", None, "other"),
        ("dev custom", "dev", None, "custom", "job.dev.yml", None, "other"),
        (
            "pr 1 ci-pytest PYTEST_SELECTION=ci/tests/test_example.py",
            "topic",
            1,
            "selection",
            None,
            "ci-pytest PYTEST_SELECTION=ci/tests/test_example.py",
            "ci-pytest",
        ),
        ("dev ci-pytest", "dev", None, "selection", None, "ci-pytest", "ci-pytest"),
    ],
)
def test_job_command_to_retained_result(
    mock_ci, target, branch, pr, mode, request_file, selection, workflow
):
    """uc03-01, uc03-06, commands-05, commands-06, job-01, job-02, job-03, job-04, sys01-10, sys05-18: Execute the requested job through the CLI.

    Scenario:
    - Create a committed checkout with standard PR/DEV/MAIN and custom PR/DEV jobs.
    - Submit an owner job command and simulate the GitHub response for its current head.
    - Expect the exact workflow request, source SHA, target and original command data.
    - Execute the selected job locally with simulated Woodpecker and inspect job.json,
      workflow results and the manifest. No live workflow is started.
    """
    repo = mock_ci.repository
    rev = mock_ci.advance_branch(branch)
    mock_ci.git(mock_ci.checkout, "switch", "dev")
    reason = "Verify | $(not shell)"
    app = "Fixture app"
    command = f'/ci job {target} --reason "{reason}"'
    if pr is not None:
        mock_ci.expect_gh(
            "api",
            f"repos/{repo}/pulls/{pr}",
            response={
                "number": pr,
                "state": "open",
                "head": {"ref": branch, "sha": rev, "repo": {"full_name": repo}},
                "base": {"ref": "dev", "repo": {"full_name": repo}},
            },
        )
    else:
        mock_ci.expect_gh(
            "api", f"repos/{repo}/git/ref/heads/{branch}", response={"object": {"sha": rev}}
        )
    inputs = {"target": mode, "expected_revision": rev}
    if branch != "main":
        inputs.update(source_branch=branch, pr=str(pr or ""))
    else:
        mock_ci.expect_gh(
            "api",
            f"repos/{repo}/contents/.github/workflows/ci.yml?ref={rev}",
            response={"content": base64.b64encode(b"\n      build_origin:\n").decode()},
        )
    if selection:
        inputs["selection"] = selection
    origin = mock_ci.origin(command, reason=reason, application=app)
    inputs["build_origin"] = json.dumps(origin, separators=(",", ":"))
    dispatch = mock_ci.expect_dispatch("ci.yml", "main" if branch == "main" else "commands", inputs)
    report = mock_ci.submit(command, application=app)
    assert report["result"]["revision"] == rev
    assert report["result"]["state"] == "requested"
    assert report["result"]["branch"] == branch
    assert report["result"]["pr"] == pr
    assert report["result"]["mode"] == ("standard" if mode in ("job", "main") else mode)
    assert mock_ci.gh_calls.count(dispatch) == 1
    assert not mock_ci.native_calls

    # Simulate the hosted handoff from the actual workflow arguments.
    sent = next(call for call in mock_ci.gh_calls if call[:2] == ("workflow", "run"))
    output = mock_ci.build_dispatched(sent)
    job = json.loads((output / "job.json").read_text())
    assert job["revision"] == rev
    assert job["build_trigger"] == {
        **origin,
        "target": f"PR #{pr}" if pr else branch.upper(),
        "workflow_actor": "github-actions[bot]",
        "retry_actor": None,
        "run_id": "42",
        "attempt": "1",
    }
    assert report["build_origin"] == origin
    summary = (output / "reports/summary.md").read_text()
    assert "Verify &#124; $(not shell)" in summary
    assert job["request_file"] == request_file
    assert job["pr"] == pr
    expected = [workflow, "packages"] if branch == "main" else [workflow]
    assert job["workflows"] == expected
    assert all(job["workflow_results"][name]["exit_code"] == 0 for name in expected)
    assert all(f"| {name} | passed | 0 |" in summary for name in expected)
    if workflow == "ci-pytest":
        assert job["test_suites"] == {
            "ci-unit": {"passed": 1, "failed": 0, "errors": 0, "skipped": 0}
        }
        assert "| CI unit | 1 | 0 | 0 | 0 |" in summary
    assert json.loads((output / "manifest.json").read_text())["producer"] == job
    assert len(mock_ci.native_calls) == 1
    if selection:
        assert job["selection"] == selection
        selector = (
            selection.split("PYTEST_SELECTION=", 1)[1]
            if "PYTEST_SELECTION=" in selection
            else "ci/tests"
        )
        assert job["parameters"] == {"PYTEST_SELECTION": selector}
        assert f"PYTEST_SELECTION={selector}" in mock_ci.native_calls[0]
    else:
        assert job["parameters"] == {}


@pytest.mark.parametrize("failure", ["native", "source-changed"])
def test_failed_dispatched_job(mock_ci, failure):
    """sys01-03, sys05-03, job-02: Retain a failed job without reporting success.

    Scenario:
    - Dispatch a job for the exact current DEV SHA.
    - Either simulate a failing test or advance DEV before the hosted checkout.
    - Run the dispatched job and check the actual exit code and saved report.
      A changed checkout must not invoke Woodpecker.
    """
    repo, rev = mock_ci.repository, mock_ci.revision
    command = f"/ci job dev {rev}"
    mock_ci.expect_gh("api", f"repos/{repo}/git/ref/heads/dev", response={"object": {"sha": rev}})
    dispatch = mock_ci.expect_dispatch(
        "ci.yml",
        "commands",
        {
            "target": "job",
            "expected_revision": rev,
            "source_branch": "dev",
            "pr": "",
            "build_origin": json.dumps(mock_ci.origin(command), separators=(",", ":")),
        },
    )
    mock_ci.submit(command)
    assert mock_ci.gh_calls.count(dispatch) == 1
    if failure == "native":
        mock_ci.native_exit = 7
        output = mock_ci.build_dispatched(dispatch, expected_exit=7)
    else:
        changed = mock_ci.advance_branch("dev")
        output = mock_ci.build_dispatched(dispatch, expected_exit=1)
    job = json.loads((output / "job.json").read_text())
    assert job["passed"] is False
    assert json.loads((output / "manifest.json").read_text())["producer"] == job
    summary = (output / "reports/summary.md").read_text()
    assert "| Result | failed |" in summary
    if failure == "native":
        assert job["revision"] == rev and job["exit_code"] == 7
        assert job["test_counts"]["failed"] == 1
        assert job["test_suites"] == {
            "ci-unit": {"passed": 0, "failed": 1, "errors": 0, "skipped": 0}
        }
        assert job["workflow_results"]["ci-pytest"]["exit_code"] == 7
        assert "| ci-pytest | failed | 7 | tests/ci-unit.xml |" in summary
        assert len(mock_ci.native_calls) == 1
    else:
        assert job["revision"] == changed and job["exit_code"] is None
        assert job["error"] == "Checkout revision does not match request"
        assert "## Workflow results" not in summary
        assert not mock_ci.native_calls
