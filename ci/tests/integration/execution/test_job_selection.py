"""
---
kind: tests
component: job
purpose: Select exact workflows and reject incompatible job requests.
tests:
  - ci/ci_tools/cli.py
  - ci/ci_tools/execution/job.py
  - ci/ci_tools/execution/job_selection.py
context:
  architecture: ci/docs/architecture/job.md
  requirements: ci/docs/design/job.yml
---
"""

import json
from unittest.mock import patch

import pytest

from ci.ci_tools.cli import main
from ci.ci_tools.execution.job import execute_job


@pytest.mark.parametrize(
    "request_file,workflow",
    [
        (".ci/pr.yml", "selected"),
        (".ci/dev.yml", "other"),
        (".ci/main.yml", "other"),
        ("job.pr.yml", "other"),
        ("job.dev.yml", "selected"),
    ],
)
def test_target_request_is_independent(job_checkout, tmp_path, monkeypatch, request_file, workflow):
    """job-03, sys01-06, sys01-07: Run the requested job through the public CLI and retain its identity."""
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    for name, selected in (
        (".ci/dev.yml", "other"),
        (".ci/main.yml", "other"),
        ("job.pr.yml", "other"),
        ("job.dev.yml", "selected"),
    ):
        (job_checkout / name).write_text(f"workflows: [{selected}]\nparameters: {{}}\n")
    with patch("ci.ci_tools.execution.job.run_process", return_value=0) as run:
        argv = [
            "job",
            "--root",
            str(job_checkout),
            "--output",
            str(tmp_path / "run"),
            "--request",
            request_file,
        ]
        assert main(argv) == 0
    assert run.call_args.args[1][-1] == str(job_checkout / f".woodpecker/{workflow}.yml")
    record = json.loads((tmp_path / "run/job.json").read_text())
    assert record["request_file"] == request_file
    import hashlib

    assert (
        record["job_sha256"]
        == hashlib.sha256((job_checkout / request_file).read_bytes()).hexdigest()
    )


def test_missing_custom_does_not_fall_back(job_checkout, tmp_path, monkeypatch):
    """job-03: A missing explicit custom request fails without executing the standard job."""
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    with patch("ci.ci_tools.execution.job.run_process") as run:
        assert execute_job(job_checkout, tmp_path / "run", request_file="job.pr.yml") == 1
    run.assert_not_called()


@pytest.mark.parametrize(
    "selection,expected",
    [
        ("ci-pytest context", {"PYTEST_SELECTION": "ci/tests"}),
        (
            "ci-pytest PYTEST_SELECTION=ci/tests/integration/execution/test_job.py::test_changed_checkout",
            {
                "PYTEST_SELECTION": "ci/tests/integration/execution/test_job.py::test_changed_checkout"
            },
        ),
        (
            "library-pytest LIBRARY_SELECTION=tests/test_example.py::test_example[case-1]",
            {"LIBRARY_SELECTION": "tests/test_example.py::test_example[case-1]"},
        ),
        ("context", {}),
    ],
)
def test_explicit_selection(job_checkout, tmp_path, monkeypatch, selection, expected):
    """job-04, sys01-08, sys01-13: Run explicit workflows with the selected test parameters."""
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    for name in ("ci-pytest", "library-pytest", "context"):
        (job_checkout / f".woodpecker/{name}.yml").write_text("skip_clone: true\nsteps: []\n")
    # Selection never reads or rewrites any job file.
    (job_checkout / ".ci/pr.yml").write_text("invalid job file")
    output = tmp_path / "run"
    with patch("ci.ci_tools.execution.job.run_process", return_value=0) as run:
        argv = [
            "job",
            "--root",
            str(job_checkout),
            "--output",
            str(output),
            "--selection",
            selection,
        ]
        assert main(argv) == 0
    evidence = json.loads((output / "job.json").read_text())
    assert evidence["request_file"] is None
    assert evidence["selection"] == selection
    assert evidence["parameters"] == expected
    assert evidence["workflows"] == [token for token in selection.split() if "=" not in token]
    assert all(f"{key}={value}" in run.call_args.args[1] for key, value in expected.items())
    assert (job_checkout / ".ci/pr.yml").read_text() == "invalid job file"


@pytest.mark.parametrize(
    "selection",
    [
        "",
        "ci-pytest ci-pytest",
        "../context",
        "missing",
        "context JOB_OUTPUT=bad",
        "context PYTEST_SELECTION=ci/tests",
        "ci-pytest PYTEST_SELECTION=ci/tests/../src",
        "ci-pytest PYTEST_SELECTION=ci/tests;echo",
        "ci-pytest PYTEST_SELECTION=ci/tests PYTEST_SELECTION=ci/tests",
    ],
)
def test_invalid_explicit_selection(job_checkout, tmp_path, monkeypatch, selection):
    """job-04: Invalid selections never invoke Woodpecker."""
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    (job_checkout / ".woodpecker/ci-pytest.yml").write_text("skip_clone: true\nsteps: []\n")
    with patch("ci.ci_tools.execution.job.run_process") as run:
        assert execute_job(job_checkout, tmp_path / "run", selection=selection) == 1
    run.assert_not_called()


def test_cli_refuses_conflicting_job_modes():
    """job-04: The local CLI rejects explicit selection combined with a job file."""
    with pytest.raises(SystemExit) as exc:
        main(["job", "--selection", "context", "--request", ".ci/main.yml"])
    assert exc.value.code == 2
