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

import json
from pathlib import Path
from unittest.mock import patch

import pytest

from ci.ci_tools.execution.job import JobDefinition, JobExecution, execute_job, load_job

REV = "a" * 40


@pytest.fixture
def checkout(tmp_path):
    root = tmp_path / "source"
    workflows = root / ".woodpecker"
    workflows.mkdir(parents=True)
    for name in ("selected", "other"):
        (workflows / f"{name}.yml").write_text("skip_clone: true\nsteps: []\n")
    (root / ".ci").mkdir(parents=True)
    (root / ".ci/pr.yml").write_text(
        "workflows: [selected]\nparameters: {SELECTION: 'tests/test_one.py::test_a'}\n"
    )
    return root


@pytest.mark.parametrize(
    "raw_request",
    [
        "workflows: []\nparameters: {}",
        "workflows: [selected, selected]\nparameters: {}",
        "workflows: [../selected]\nparameters: {}",
        "workflows: [missing]\nparameters: {}",
        "workflows: [selected]\nparameters: {JOB_OUTPUT: override}",
        "workflows: [selected]\nparameters: {CI_REPO: override}",
        "workflows: [selected]\nparameters: {SELECTION: 4}",
        "workflows: [selected]\nparameters: {}\nparameters: {}",
    ],
)
def test_invalid_request(checkout, raw_request):
    """job-01: Reject invalid requests before native execution."""
    (checkout / ".ci/pr.yml").write_text(raw_request)
    with pytest.raises(ValueError):
        load_job(checkout)


@pytest.mark.parametrize("exit_code", [0, 7])
def test_one_native_invocation(checkout, tmp_path, exit_code, monkeypatch):
    """job-02, sys01-05, sys05-02, sys05-05: Retain the actual exit code, revision and selected workflow."""
    github_summary = tmp_path / "github.md"
    github_summary.write_text("Existing summary\n")
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(github_summary))
    monkeypatch.setenv("GITHUB_EVENT_NAME", "workflow_dispatch")
    output = tmp_path / "run"
    with (
        patch("ci.ci_tools.execution.job.subprocess.check_output", side_effect=[REV, ""]),
        patch("ci.ci_tools.execution.job.run_process", return_value=exit_code) as run,
    ):
        assert execute_job(checkout, output, expected_revision=REV, pr=1) == exit_code
    run.assert_called_once()
    argv = run.call_args.args[1]
    assert argv[-1] == str(checkout / ".woodpecker/selected.yml")
    assert "SELECTION=tests/test_one.py::test_a" in argv
    assert "JOB_OUTPUT=" + output.as_posix() in argv
    result = json.loads((output / "job.json").read_text())
    assert result["passed"] == (exit_code == 0)
    assert result["exit_code"] == exit_code and result["revision"] == REV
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


def test_multiple_native_files(checkout, tmp_path, monkeypatch):
    """job-01: Pass only selected native definitions, unchanged, in one invocation."""
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    (checkout / ".ci/pr.yml").write_text("workflows: [selected, other]\nparameters: {}\n")
    (checkout / ".woodpecker/unselected.yml").write_text("not selected")

    def native(root, argv, log, *, label):
        files = sorted(Path(argv[-1]).glob("*.yml"))
        assert [p.name for p in files] == ["other.yml", "selected.yml"]
        assert all(p.read_bytes() == (root / ".woodpecker" / p.name).read_bytes() for p in files)
        return 0

    with (
        patch("ci.ci_tools.execution.job.subprocess.check_output", side_effect=[REV, ""]),
        patch("ci.ci_tools.execution.job.run_process", side_effect=native) as run,
    ):
        assert execute_job(checkout, tmp_path / "run") == 0
    run.assert_called_once()


def test_changed_checkout(checkout, tmp_path, monkeypatch):
    """sys01-03: Do not run any native workflow when the checkout differs."""
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    with (
        patch("ci.ci_tools.execution.job.subprocess.check_output", side_effect=[REV, ""]),
        patch("ci.ci_tools.execution.job.run_process") as run,
    ):
        assert execute_job(checkout, tmp_path / "run", expected_revision="b" * 40) == 1
    run.assert_not_called()


def test_main_request_uses_separate_native_selection(checkout, tmp_path, monkeypatch):
    """job-01, sys01-09: MAIN verification uses the fixed independent request."""
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    (checkout / ".ci/main.yml").write_text("workflows: [other]\nparameters: {}\n")
    with (
        patch("ci.ci_tools.execution.job.subprocess.check_output", side_effect=[REV, ""]),
        patch("ci.ci_tools.execution.job.run_process", return_value=0) as run,
    ):
        assert execute_job(checkout, tmp_path / "run", request_file=".ci/main.yml") == 0
    assert run.call_args.args[1][-1] == str(checkout / ".woodpecker/other.yml")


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
def test_target_request_is_independent(checkout, tmp_path, monkeypatch, request_file, workflow):
    """job-03, sys01-06, sys01-07: Execute exactly the selected independent request, not another target."""
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    for name, selected in (
        (".ci/dev.yml", "other"),
        (".ci/main.yml", "other"),
        ("job.pr.yml", "other"),
        ("job.dev.yml", "selected"),
    ):
        (checkout / name).write_text(f"workflows: [{selected}]\nparameters: {{}}\n")
    with (
        patch("ci.ci_tools.execution.job.subprocess.check_output", side_effect=[REV, ""]),
        patch("ci.ci_tools.execution.job.run_process", return_value=0) as run,
    ):
        assert execute_job(checkout, tmp_path / "run", request_file=request_file) == 0
    assert run.call_args.args[1][-1] == str(checkout / f".woodpecker/{workflow}.yml")
    record = json.loads((tmp_path / "run/job.json").read_text())
    assert record["request_file"] == request_file
    import hashlib

    assert (
        record["job_sha256"] == hashlib.sha256((checkout / request_file).read_bytes()).hexdigest()
    )


def test_missing_custom_does_not_fall_back(checkout, tmp_path, monkeypatch):
    """job-03: A missing explicit custom request fails without executing the standard job."""
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    with (
        patch("ci.ci_tools.execution.job.subprocess.check_output", side_effect=[REV, ""]),
        patch("ci.ci_tools.execution.job.run_process") as run,
    ):
        assert execute_job(checkout, tmp_path / "run", request_file="job.pr.yml") == 1
    run.assert_not_called()


@pytest.mark.parametrize(
    "request_file", [".ci/pr.yml", ".ci/dev.yml", ".ci/main.yml", "job.pr.yml", "job.dev.yml"]
)
def test_cli_accepts_fixed_request_paths(tmp_path, request_file):
    """job-03: CLI exposes the same five request files as the hosted workflow."""
    from ci.ci_tools.cli import main

    with patch("ci.ci_tools.execution.job.execute_job", return_value=0) as execute:
        assert (
            main(
                [
                    "job",
                    "--root",
                    str(tmp_path),
                    "--output",
                    str(tmp_path / "out"),
                    "--request",
                    request_file,
                ]
            )
            == 0
        )
    assert execute.call_args.kwargs["request_file"] == request_file


@pytest.mark.parametrize(
    "selection,expected",
    [
        ("ci-pytest context", {"PYTEST_SELECTION": "ci/tests"}),
        (
            "ci-pytest PYTEST_SELECTION=ci/tests/execution/test_job.py::test_changed_checkout",
            {"PYTEST_SELECTION": "ci/tests/execution/test_job.py::test_changed_checkout"},
        ),
        (
            "library-pytest LIBRARY_SELECTION=tests/test_example.py::test_example[case-1]",
            {"LIBRARY_SELECTION": "tests/test_example.py::test_example[case-1]"},
        ),
        ("context", {}),
    ],
)
def test_explicit_selection(checkout, tmp_path, monkeypatch, selection, expected):
    """job-04, sys01-08, sys01-13: Run explicit workflows with the selected test parameters."""
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    for name in ("ci-pytest", "library-pytest", "context"):
        (checkout / f".woodpecker/{name}.yml").write_text("skip_clone: true\nsteps: []\n")
    # Selection never reads or rewrites any job file.
    (checkout / ".ci/pr.yml").write_text("invalid job file")
    output = tmp_path / "run"
    with (
        patch("ci.ci_tools.execution.job.subprocess.check_output", side_effect=[REV, ""]),
        patch("ci.ci_tools.execution.job.run_process", return_value=0) as run,
    ):
        assert execute_job(checkout, output, selection=selection) == 0
    evidence = json.loads((output / "job.json").read_text())
    assert evidence["request_file"] is None
    assert evidence["selection"] == selection
    assert evidence["parameters"] == expected
    assert evidence["workflows"] == [token for token in selection.split() if "=" not in token]
    assert all(f"{key}={value}" in run.call_args.args[1] for key, value in expected.items())
    assert (checkout / ".ci/pr.yml").read_text() == "invalid job file"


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
def test_invalid_explicit_selection(checkout, tmp_path, monkeypatch, selection):
    """job-04: Invalid selections never invoke Woodpecker."""
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    (checkout / ".woodpecker/ci-pytest.yml").write_text("skip_clone: true\nsteps: []\n")
    with (
        patch("ci.ci_tools.execution.job.subprocess.check_output", side_effect=[REV, ""]),
        patch("ci.ci_tools.execution.job.run_process") as run,
    ):
        assert execute_job(checkout, tmp_path / "run", selection=selection) == 1
    run.assert_not_called()


def test_explicit_cli(tmp_path):
    """job-04: The local CLI selects the same workflows without a job file."""
    from ci.ci_tools.cli import main

    with patch("ci.ci_tools.execution.job.execute_job", return_value=0) as execute:
        assert main(["job", "--root", str(tmp_path), "--selection", "context"]) == 0
    assert execute.call_args.kwargs["selection"] == "context"
    assert execute.call_args.kwargs["request_file"] is None
    with pytest.raises(SystemExit):
        main(["job", "--selection", "context", "--request", ".ci/main.yml"])


@pytest.mark.parametrize("code", [0, 7])
def test_native_workflow_marker_uses_actual_shell_exit(tmp_path, code, monkeypatch):
    """job-05: Record actual workflow exit status independently of the aggregate job."""
    import subprocess

    from ci.ci_tools.storage.workflow_evidence import read_workflow_results

    script = Path(__file__).resolve().parents[2] / "ci_tools/execution/workflow_result.sh"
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

    script = Path(__file__).resolve().parents[2] / "ci_tools/execution/workflow_result.sh"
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


def test_workflow_evidence_distinguishes_unfinished_and_unexecuted(tmp_path):
    """job-05: Do not invent a result for a workflow that did not finish."""
    from ci.ci_tools.storage.workflow_evidence import read_workflow_results

    reports = tmp_path / "reports/workflows"
    reports.mkdir(parents=True)
    (reports / "selected.txt").write_text("started\ntests/unit.xml\n")
    assert read_workflow_results(tmp_path, ["selected", "other"]) == {
        "selected": {"exit_code": None, "paths": ["tests/unit.xml"]}
    }
    (reports / "other.txt").write_text("started\ntests\nexit=0\n")
    with pytest.raises(ValueError, match="Overlapping"):
        read_workflow_results(tmp_path, ["selected", "other"])


def test_job_retains_native_workflow_results(checkout, tmp_path, monkeypatch):
    """job-05: Keep separate observed outcomes and the actual request parameters."""
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    (checkout / ".ci/pr.yml").write_text(
        "workflows: [selected, other]\nparameters: {SELECTION: one}\n"
    )
    output = tmp_path / "run"

    def native(root, argv, log, *, label):
        reports = output / "reports/workflows"
        reports.mkdir(parents=True)
        (reports / "selected.txt").write_text("started\ntests/unit.xml\nexit=7\n")
        return 7

    with (
        patch("ci.ci_tools.execution.job.subprocess.check_output", side_effect=[REV, ""]),
        patch("ci.ci_tools.execution.job.run_process", side_effect=native),
    ):
        assert execute_job(checkout, output) == 7
    record = json.loads((output / "job.json").read_text())
    assert record["workflow_results"] == {"selected": {"exit_code": 7, "paths": ["tests/unit.xml"]}}
    assert record["parameters"] == {"SELECTION": "one"}


def test_repository_workflows_declare_output_and_result():
    """job-05: Each native repository workflow records its own execution and output paths."""
    import yaml

    root = Path(__file__).resolve().parents[3]
    for path in (root / ".woodpecker").glob("*.yml"):
        definition = yaml.safe_load(path.read_text())
        commands = definition["steps"][0]["commands"]
        assert f"workflow_name={path.stem}\n" in commands[0]
        assert "workflow_paths=" in commands[0]
        assert ". ci/ci_tools/execution/workflow_result.sh" in commands[0]


@pytest.mark.parametrize("exit_code", [0, 7])
def test_retained_trigger_is_part_of_build_evidence(checkout, tmp_path, monkeypatch, exit_code):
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
    with (
        patch("ci.ci_tools.execution.job.subprocess.check_output", side_effect=[REV, ""]),
        patch("ci.ci_tools.execution.job.run_process", return_value=exit_code),
    ):
        assert execute_job(checkout, output) == exit_code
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
def test_successful_process_with_invalid_workflow_evidence(checkout, tmp_path, marker):
    """job-02, sys05-01, sys05-04: Do not report a passed job with invalid evidence."""
    from ci.ci_tools.storage.run_record import compact_job

    output = tmp_path / "run"

    def native(root, argv, log, *, label):
        reports = output / "reports/workflows"
        reports.mkdir(parents=True)
        (reports / "selected.txt").write_text(marker)
        return 0

    with (
        patch("ci.ci_tools.execution.job.subprocess.check_output", side_effect=[REV, ""]),
        patch("ci.ci_tools.execution.job.run_process", side_effect=native),
    ):
        assert execute_job(checkout, output) == 1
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


def test_independent_job_objects(checkout, tmp_path):
    """job-02, job-03: Two jobs keep separate requests and results."""
    (checkout / ".ci/dev.yml").write_text("workflows: [other]\nparameters: {}\n")
    first = JobExecution(checkout, tmp_path / "pr", expected_revision=REV, pr=42)
    second = JobExecution(checkout, tmp_path / "dev", request_file=".ci/dev.yml")
    assert not first.output.exists()
    assert not second.output.exists()
    with (
        patch("ci.ci_tools.execution.job.subprocess.check_output", side_effect=[REV, ""] * 2),
        patch("ci.ci_tools.execution.job.run_process", side_effect=[0, 7]),
    ):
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


@pytest.mark.parametrize("request_file", ["job.yml", "ci/jobs/pr.yml", "../job.yml", "other.yml"])
def test_historical_job_files_are_not_executable(checkout, tmp_path, request_file):
    """job-03: Only current job definitions can be executed."""
    with pytest.raises(ValueError, match="Unknown job request file"):
        JobExecution(checkout, tmp_path / "run", request_file=request_file)
    with pytest.raises(ValueError, match="Unknown job request file"):
        load_job(checkout, request_file)
    assert not (tmp_path / "run").exists()


def test_job_definition_is_shared_by_execution(checkout, tmp_path):
    """job-03: The job object uses the selected definition, not an arbitrary path."""
    job = JobExecution(checkout, tmp_path / "run", request_file=JobDefinition.DEV)
    assert job.definition is JobDefinition.DEV
    assert JobExecution(checkout, tmp_path / "default").definition is JobDefinition.PR
    assert JobExecution(checkout, tmp_path / "direct", selection="selected").definition is None
