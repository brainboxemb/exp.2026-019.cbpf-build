"""
---
kind: tests
component: job
purpose: Verify the job adapter's workflow selection, rejected inputs and retained invocation evidence, not the native Woodpecker executor.
context:
  architecture: ci/docs/architecture/job.md
  requirements: ci/docs/design/job.yml
---
"""

# Run the job adapter against a committed local Git checkout from MockCI.
# Substitute only Woodpecker's process result or marker files to exercise error cases.
# The shell-marker tests run the real shell helper without MockCI.

import json
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest

from ci.ci_tools.cli import main
from ci.ci_tools.execution.job import JobExecution, execute_job

@pytest.fixture
def job_checkout(mock_ci):
    """Provide the adapter tests with committed workflow files and a real Git HEAD."""
    for name in ("selected", "other"):
        mock_ci.write(f".woodpecker/{name}.yml", "skip_clone: true\nsteps: []\n")
    mock_ci.write(
        ".ci/pr.yml",
        "workflows: [selected]\nparameters: {SELECTION: 'tests/test_one.py::test_a'}\n",
    )
    (mock_ci.checkout / "job.pr.yml").unlink()
    (mock_ci.checkout / "job.dev.yml").unlink()
    mock_ci.git(mock_ci.checkout, "add", "-A")
    mock_ci.git(mock_ci.checkout, "commit", "-m", "Adapter test configuration")
    return mock_ci.checkout


def head(root):
    """Read the real revision that the adapter is expected to execute."""
    return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()


@pytest.mark.parametrize("exit_code", [0, 7])
def test_one_native_invocation(job_checkout, tmp_path, exit_code, monkeypatch):
    """job-02, sys01-05, sys05-02, sys05-05: Retain the actual exit code, revision and selected workflow."""
    github_summary = tmp_path / "github.md"
    github_summary.write_text("Existing summary\n")
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(github_summary))
    monkeypatch.setenv("GITHUB_EVENT_NAME", "workflow_dispatch")
    output = tmp_path / "run"
    with patch("ci.ci_tools.execution.job.run_process", return_value=exit_code) as run,
    ):
        assert execute_job(job_checkout, output, expected_revision=head(job_checkout), pr=1) == exit_code
    run.assert_called_once()
    argv = run.call_args.args[1]
    assert argv[-1] == str(job_checkout / ".woodpecker/selected.yml")
    assert "SELECTION=tests/test_one.py::test_a" in argv
    assert "JOB_OUTPUT=" + output.as_posix() in argv
    result = json.loads((output / "job.json").read_text())
    assert result["passed"] == (exit_code == 0)
    assert result["exit_code"] == exit_code and result["revision"] == head(job_checkout)
    assert result["workflows"] == ["selected"]
    assert result["pr"] == 1
    assert result["event"] == "workflow_dispatch"
    events = [json.loads(line) for line in (output / "logs/events.jsonl").read_text().splitlines()]
    assert [event["event"] for event in events] == ["job_started", "job_finished"]
    assert events[-1]["source_event"] == result["event"]
    assert events[-1]["exit_code"] == exit_code
    from ci.ci_tools.storage.artifacts import fingerprint

    manifest = json.loads((output / "manifest.json").read_text())
    assert manifest["schema_version"] == 2
    assert manifest["files"]["job.json"] == fingerprint(output / "job.json")
    assert manifest["producer"] == result
    assert manifest["files"]["reports/summary.md"] == fingerprint(output / "reports/summary.md")
    summary = (output / "reports/summary.md").read_text()
    assert f"| Result | {'passed' if exit_code == 0 else 'failed'} |" in summary
    assert github_summary.read_text() == "Existing summary\n"


def test_multiple_native_files(job_checkout, tmp_path, monkeypatch):
    """job-01: Pass only selected native definitions, unchanged, in one invocation."""
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    (job_checkout / ".ci/pr.yml").write_text("workflows: [selected, other]\nparameters: {}\n")
    (job_checkout / ".woodpecker/unselected.yml").write_text("not selected")

    def native(root, argv, log, *, label):
        files = sorted(Path(argv[-1]).glob("*.yml"))
        assert [p.name for p in files] == ["other.yml", "selected.yml"]
        assert all(p.read_bytes() == (root / ".woodpecker" / p.name).read_bytes() for p in files)
        return 0

    with patch("ci.ci_tools.execution.job.run_process", side_effect=native) as run:
        assert execute_job(job_checkout, tmp_path / "run") == 0
    run.assert_called_once()


def test_changed_checkout(job_checkout, tmp_path, mock_ci):
    """sys01-03: Do not run any native workflow when the checkout differs.

    Scenario:
    - Read the committed checkout SHA and create a new local commit.
    - Run the job against the earlier requested SHA.
    - The adapter reads the new HEAD, reports the mismatch and never starts Woodpecker.
    """
    requested = head(job_checkout)
    mock_ci.write("new-source.txt", "Changed source\n")
    mock_ci.git(job_checkout, "add", "new-source.txt")
    mock_ci.git(job_checkout, "commit", "-m", "Change after request")
    output = tmp_path / "run"
    assert execute_job(job_checkout, output, expected_revision=requested) == 1
    assert not mock_ci.native_calls
    result = json.loads((output / "job.json").read_text())
    assert result["revision"] == head(job_checkout) != requested
    assert result["error"] == "Checkout revision does not match request"
    assert result["passed"] is False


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
        ("job.dev.yml", "selected"):
        (job_checkout / name).write_text(f"workflows: [{selected}]\nparameters: {{}}\n")
    with patch("ci.ci_tools.execution.job.run_process", return_value=0) as run,
    ):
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


@pytest.mark.parametrize("code", [0, 7])
def test_native_workflow_marker_uses_actual_shell_exit(tmp_path, code, monkeypatch):
    """job-05: Record actual workflow exit status independently of the aggregate job."""
    import subprocess

    from ci.ci_tools.storage.workflow_evidence import read_workflow_results

    script = Path(__file__).resolve().parents[3] / "ci_tools/execution/workflow_result.sh"
    monkeypatch.setenv("JOB_OUTPUT", str(tmp_path))
    result = subprocess.run(
        [
            "sh",
            "-c",
            'workflow_name=selected; workflow_paths=tests/unit.xml; . "$1"; exit "$2"',
            "sh",
            str(script),
            str(code),
        ],
        check=False,
    )
    assert result.returncode == code
    assert read_workflow_results(tmp_path, ["selected", "other"]) == {
        "selected": {"exit_code": code, "paths": ["tests/unit.xml"]}
    }


def test_native_workflow_marker_records_command_failure(tmp_path, monkeypatch):
    """job-05: A failing command stops the workflow and records failure."""
    import subprocess

    from ci.ci_tools.storage.workflow_evidence import read_workflow_results

    script = Path(__file__).resolve().parents[3] / "ci_tools/execution/workflow_result.sh"
    monkeypatch.setenv("JOB_OUTPUT", str(tmp_path))
    result = subprocess.run(
        [
            "sh",
            "-c",
            'workflow_name=selected; workflow_paths=""; . "$1"; false; exit 0',
            "sh",
            str(script),
        ],
        check=False,
    )
    assert result.returncode == 1
    assert read_workflow_results(tmp_path, ["selected"]) == {
        "selected": {"exit_code": 1, "paths": []}
    }


def test_job_retains_native_workflow_results(job_checkout, tmp_path, monkeypatch):
    """job-05: Keep separate observed outcomes and the actual request parameters."""
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    (job_checkout / ".ci/pr.yml").write_text(
        "workflows: [selected, other]\nparameters: {SELECTION: one}\n"
    )
    output = tmp_path / "run"

    def native(root, argv, log, *, label):
        reports = output / "reports/workflows"
        reports.mkdir(parents=True)
        (reports / "selected.txt").write_text("started\ntests/unit.xml\nexit=7\n")
        return 7

    with (
        patch("ci.ci_tools.execution.job.run_process", side_effect=native):
        assert execute_job(job_checkout, output) == 7
    record = json.loads((output / "job.json").read_text())
    assert record["workflow_results"] == {"selected": {"exit_code": 7, "paths": ["tests/unit.xml"]}}
    assert record["parameters"] == {"SELECTION": "one"}


def test_repository_workflows_declare_output_and_result():
    """job-05: Each native repository workflow records its own execution and output paths."""
    import yaml

    root = Path(__file__).resolve().parents[4]
    for path in (root / ".woodpecker").glob("*.yml"):
        definition = yaml.safe_load(path.read_text())
        commands = definition["steps"][0]["commands"]
        assert f"workflow_name={path.stem}\n" in commands[0]
        assert "workflow_paths=" in commands[0]
        assert ". ci/ci_tools/execution/workflow_result.sh" in commands[0]


@pytest.mark.parametrize("exit_code", [0, 7])
def test_retained_trigger_is_part_of_build_evidence(job_checkout, tmp_path, monkeypatch, exit_code):
    """job-06, sys05-15, sys05-18: Preserve the trigger and reason on success and failure."""
    from ci.ci_tools.storage.run_record import compact_job

    trigger = {
        "target": "DEV",
        "trigger": "issue_comment",
        "requested_by": "owner",
        "application": "ChatGPT Codex Connector",
        "workflow_actor": "github-actions[bot]",
        "command": '/ci job dev --reason "Verify CR-078"',
        "reason": "Verify CR-078",
        "source": "https://github.com/owner/repo/issues/1#issuecomment-42",
        "run_id": "42",
        "attempt": "1",
        "retry_actor": None,
    }
    source = tmp_path / "trigger.json"
    source.write_text(json.dumps(trigger))
    monkeypatch.setenv("CI_BUILD_TRIGGER_FILE", str(source))
    monkeypatch.setenv("GITHUB_RUN_ID", "42")
    monkeypatch.setenv("GITHUB_RUN_ATTEMPT", "1")
    output = tmp_path / "run"
    with patch("ci.ci_tools.execution.job.run_process", return_value=exit_code):
        assert execute_job(job_checkout, output) == exit_code
    evidence = json.loads((output / "job.json").read_text())
    manifest = json.loads((output / "manifest.json").read_text())
    assert evidence["build_trigger"] == trigger
    assert manifest["producer"]["build_trigger"] == trigger
    assert compact_job(evidence)["build_trigger"] == trigger
    summary = (output / "reports/summary.md").read_text()
    assert summary.startswith("## Build trigger\n")
    assert "| Reason | Verify CR-078 |" in summary


@pytest.mark.parametrize(
    "marker",
    ["invalid start\n", "started\nexit=7\n", "started\n"],
)
def test_successful_process_with_invalid_workflow_evidence(job_checkout, tmp_path, marker):
    """job-02, sys05-01, sys05-04: Do not report a passed job with invalid evidence."""
    from ci.ci_tools.storage.run_record import compact_job

    output = tmp_path / "run"

    def native(root, argv, log, *, label):
        reports = output / "reports/workflows"
        reports.mkdir(parents=True)
        (reports / "selected.txt").write_text(marker)
        return 0

    with patch("ci.ci_tools.execution.job.run_process", side_effect=native):
        assert execute_job(job_checkout, output) == 1
    result = json.loads((output / "job.json").read_text())
    assert result["exit_code"] == 0
    assert result["passed"] is False
    assert result["workflow_evidence_error"] == result["error"]
    assert json.loads((output / "manifest.json").read_text())["producer"] == result
    summary = (output / "reports/summary.md").read_text()
    assert "| Result | failed |" in summary
    assert "| Exit code | 0 |" in summary
    assert result["error"] in summary
    with pytest.raises(ValueError):
        compact_job(result)


def test_independent_job_objects(job_checkout, tmp_path):
    """job-02, job-03: Two jobs keep separate requests and results."""
    (job_checkout / ".ci/dev.yml").write_text("workflows: [other]\nparameters: {}\n")
    first = JobExecution(job_checkout, tmp_path / "pr", expected_revision=head(job_checkout), pr=42)
    second = JobExecution(job_checkout, tmp_path / "dev", request_file=".ci/dev.yml")
    assert not first.output.exists()
    assert not second.output.exists()
    with patch("ci.ci_tools.execution.job.run_process", side_effect=[0, 7]):
        assert first.run() == 0
        assert second.run() == 7
    assert first.result["workflows"] == ["selected"]
    assert second.result["workflows"] == ["other"]
    assert first.result["pr"] == 42
    assert second.result["pr"] is None
    assert first.result["exit_code"] == 0
    assert second.result["exit_code"] == 7
    assert json.loads((first.output / "job.json").read_text()) == first.result
    assert json.loads((second.output / "job.json").read_text()) == second.result
