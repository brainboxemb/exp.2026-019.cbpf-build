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
    """uc03-01, commands-05, commands-06, job-01, job-02, job-03, job-04, sys01-10: Execute the requested job through the CLI.

    Scenario:
    - Create a committed checkout with standard PR/DEV/MAIN and custom PR/DEV jobs.
    - Submit an owner job command and simulate the GitHub response for its current head.
    - Expect the exact workflow request, source SHA, target and original command data.
    - Execute the selected job locally with simulated Woodpecker and inspect job.json,
      workflow results and the manifest. No live workflow is started.
    """
    repo, rev = mock_ci.repository, mock_ci.revision
    command = f"/ci job {target}"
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
    inputs["build_origin"] = json.dumps(mock_ci.origin(command), separators=(",", ":"))
    dispatch = mock_ci.expect_dispatch("ci.yml", "main" if branch == "main" else "commands", inputs)
    report = mock_ci.submit(command)
    assert report["result"]["revision"] == rev
    assert report["result"]["state"] == "requested"
    assert report["result"]["branch"] == branch
    assert report["result"]["pr"] == pr
    assert report["result"]["mode"] == ("standard" if mode in ("job", "main") else mode)
    assert mock_ci.gh_calls.count(dispatch) == 1
    assert not mock_ci.native_calls

    # Simulate the hosted handoff from the actual workflow arguments.
    sent = next(call for call in mock_ci.gh_calls if call[:2] == ("workflow", "run"))
    actual = dict(sent[i + 1].split("=", 1) for i, arg in enumerate(sent) if arg == "-f")
    selected = actual.get("selection")
    actual_pr = int(actual["pr"]) if actual.get("pr") else None
    actual_branch = actual.get("source_branch", "main")
    actual_request = {
        "job": ".ci/pr.yml" if actual_pr else ".ci/dev.yml",
        "main": ".ci/main.yml",
        "custom": "job.pr.yml" if actual_pr else "job.dev.yml",
        "selection": None,
    }[actual["target"]]
    output = mock_ci.build(
        branch=actual_branch, pr=actual_pr, request=actual_request, selection=selected
    )
    job = json.loads((output / "job.json").read_text())
    assert job["revision"] == actual["expected_revision"]
    assert job["request_file"] == request_file
    assert job["pr"] == pr
    expected = [workflow, "packages"] if branch == "main" else [workflow]
    assert job["workflows"] == expected
    assert all(job["workflow_results"][name]["exit_code"] == 0 for name in expected)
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
