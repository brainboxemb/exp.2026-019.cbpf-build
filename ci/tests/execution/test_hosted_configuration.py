"""
---
kind: tests
component: hosted-configuration
purpose: Verify checked-in GitHub trigger, command trust and artifact retention settings.
context:
  architecture: ci/docs/architecture/execution.md
---
"""

# Check the actual GitHub Actions configuration, not the Python implementation.
# Verify which events may run jobs, which source is trusted, and how long artifacts
# are retained. Run the summary shell step with temporary files for successful,
# failed and skipped jobs. No GitHub service is contacted.

import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[3]


def read_yaml(path):
    """Read workflow YAML without treating the on key as a boolean."""
    return yaml.load((ROOT / path).read_text(encoding="utf-8"), Loader=yaml.BaseLoader)


def test_command_listener_uses_fixed_active_ref():
    """commands-01: Receive owner commands on MAIN and check out only the active commands ref.

    Scenario:
    - Read the checked-in commands.yml workflow.
    - Expect created issue comments and manual dispatch, a MAIN-only guard that checks owner
      identity, exactly one checkout at refs/heads/commands and python -m ci remote as the
      authenticated handler.
    - This is a static configuration check, not a live authorization test.
    """
    workflow = read_yaml(".github/workflows/commands.yml")
    assert set(workflow["on"]) == {"issue_comment", "workflow_dispatch"}
    assert workflow["on"]["issue_comment"]["types"] == ["created"]
    job = workflow["jobs"]["command"]
    assert "github.ref == 'refs/heads/main'" in job["if"]
    assert "github.event.repository.owner.id" in job["if"]
    checkouts = [
        step for step in job["steps"] if step.get("uses", "").startswith("actions/checkout@")
    ]
    assert len(checkouts) == 1
    assert checkouts[0]["with"]["ref"] == "refs/heads/commands"
    handler = next(
        step for step in job["steps"] if step.get("name") == "Execute authenticated command"
    )
    assert handler["run"] == "python -m ci remote"


def test_automatic_main_trigger_configuration():
    """sys01-10, sys01-11, sys01-12: Configure automatic verification only for MAIN and DEV-to-MAIN.

    Scenario:
    - Read ci.yml and inspect its automatic push/PR triggers and job conditions.
    - Expect both automatic targets to be MAIN, a DEV-source and same-repository guard for PRs, and
      selection of .ci/main.yml for automatic and explicit MAIN jobs.
    """
    workflow = read_yaml(".github/workflows/ci.yml")
    assert workflow["on"]["push"]["branches"] == ["main"]
    assert workflow["on"]["pull_request"]["branches"] == ["main"]
    job = workflow["jobs"]["job"]
    assert "github.head_ref == 'dev'" in job["if"]
    assert "github.event.pull_request.head.repo.full_name == github.repository" in job["if"]
    assert (
        "github.event_name != 'workflow_dispatch' || inputs.target == 'main'"
        in job["env"]["JOB_REQUEST"]
    )
    assert "'.ci/main.yml'" in job["env"]["JOB_REQUEST"]


def test_retention_configuration():
    """sys06-10: Configure 30-day retention for every independent build artifact group.

    Scenario:
    - Read the retain-results composite action and find its upload-artifact steps.
    - Expect five independent uploads, each configured with retention-days=30.
    """
    action = read_yaml(".github/actions/retain-results/action.yml")
    uploads = [
        step
        for step in action["runs"]["steps"]
        if step.get("uses", "").startswith("actions/upload-artifact@")
    ]
    assert len(uploads) == 5
    assert all(step["with"]["retention-days"] == "30" for step in uploads)


def test_hosted_controller_executes_checkout_source():
    """sys01-04: Hosted execution checks out the requested revision and invokes the source CLI.

    Scenario:
    - Read the build job in ci.yml.
    - Expect checkout of EXPECTED_REVISION, installation from requirements-config.txt, then python
      -m ci job with the supplied arguments and GITHUB_STEP_SUMMARY unset.
    - Check the checkout, install and execution order; no live runner is started.
    """
    workflow = read_yaml(".github/workflows/ci.yml")
    steps = workflow["jobs"]["job"]["steps"]
    checkout = next(step for step in steps if step.get("uses", "").startswith("actions/checkout@"))
    assert checkout["with"]["ref"] == "${{ env.EXPECTED_REVISION }}"
    install = next(step for step in steps if step.get("name") == "Install job configuration loader")
    assert install["run"] == "python -m pip install -r ci/requirements-config.txt"
    execute = next(step for step in steps if step.get("name") == "Execute selected job")
    assert 'env -u GITHUB_STEP_SUMMARY python -m ci job "${args[@]}"' in execute["run"]
    assert steps.index(checkout) < steps.index(install) < steps.index(execute)


def test_source_verification_workflows_are_independent():
    """sys02-02, sys02-03, sys02-08, sys02-09, sys02-10: Configure independent CI test workflows.

    Scenario:
    - Read the standard PR and DEV jobs and their pytest/Behave workflows.
    - Expect lint, CI pytest and CI Behave only, with ci/tests and ci/features as defaults and
      selectors passed to the test commands.
    - Expect no consumer selector, wheel installation/build or mkdocs command in either test
      workflow.
    """
    for name in ("pr", "dev"):
        job = read_yaml(f".ci/{name}.yml")
        assert set(job["workflows"]) == {"ci-lint", "ci-pytest", "ci-behave"}
        assert job["parameters"]["PYTEST_SELECTION"] == "ci/tests"
        assert job["parameters"]["BEHAVE_SELECTION"] == "ci/features"
    pytest_job = read_yaml(".woodpecker/ci-pytest.yml")
    behave_job = read_yaml(".woodpecker/ci-behave.yml")
    pytest_commands = pytest_job["steps"][0]["commands"]
    behave_commands = behave_job["steps"][0]["commands"]
    assert any("python -m pytest -q -c ci/pyproject.toml" in cmd for cmd in pytest_commands)
    assert any("PYTEST_SELECTION" in cmd for cmd in pytest_commands)
    assert any("python -m behave" in cmd and "BEHAVE_SELECTION" in cmd for cmd in behave_commands)
    for commands in (pytest_commands, behave_commands):
        assert not any(
            forbidden in command
            for command in commands
            for forbidden in ("pip install .", "python -m build", "mkdocs", "LIBRARY_SELECTION")
        )


@pytest.mark.parametrize("outcome", ["success", "failure", "skipped"])
@pytest.mark.parametrize("has_report", [True, False])
def test_publish_build_summary(tmp_path, monkeypatch, outcome, has_report):
    """summary-03, sys05-14: Publish exact retained Markdown or an honest unavailable report.

    Scenario:
    - Use the actual Publish build summary shell step with a simulated success, failure or skipped
      job, with or without a saved summary.md.
    - Expect the step configured to run always after execution and before retention. Run it with
      bash and a preexisting GitHub summary.
    - When present, expect exact appended report bytes and no change to the original. Otherwise
      expect unavailable trigger/report, run 42/3 and actual status, without creating a report.
    """
    workflow = read_yaml(".github/workflows/ci.yml")
    steps = workflow["jobs"]["job"]["steps"]
    execute = next(step for step in steps if step.get("name") == "Execute selected job")
    publish = next(step for step in steps if step.get("name") == "Publish build summary")
    retain = next(step for step in steps if step.get("uses") == "./.github/actions/retain-results")
    assert publish["if"] == "always()"
    assert publish["env"]["BUILD_OUTCOME"] == "${{ steps.execute.outcome }}"
    assert steps.index(execute) < steps.index(publish) < steps.index(retain)
    output = tmp_path / "run"
    report = output / "reports/summary.md"
    monkeypatch.delenv("RUNNER_TEMP", raising=False)
    content = f"## Build trigger\n\nOriginal request\n\n## Woodpecker job\n\nResult: {outcome}\n"
    if has_report:
        report.parent.mkdir(parents=True)
        report.write_text(content)
    summary = tmp_path / "github.md"
    summary.write_text("Existing summary\n")
    for key, value in {
        "RUN_OUTPUT": str(output),
        "GITHUB_STEP_SUMMARY": str(summary),
        "BUILD_OUTCOME": outcome,
        "GITHUB_RUN_ID": "42",
        "GITHUB_RUN_ATTEMPT": "3",
    }.items():
        monkeypatch.setenv(key, value)
    subprocess.run(["bash", "-e", "-o", "pipefail", "-c", publish["run"]], check=True)
    if has_report:
        assert summary.read_text() == "Existing summary\n" + content
        assert report.read_text() == content
    else:
        text = summary.read_text()
        assert "## Build trigger" in text
        assert "Original request unavailable" in text
        assert "Build report unavailable" in text
        assert "Run: 42 / 3" in text
        assert f"Execution status: {outcome}" in text
        assert not report.exists()


@pytest.mark.parametrize("has_report", [True, False])
def test_controller_publishes_prepared_trigger_for_old_or_failed_source(
    tmp_path, monkeypatch, has_report
):
    """summary-05, sys05-15: Show original trigger even when the source has no trigger header.

    Scenario:
    - Use the actual summary shell step with a prepared trigger file, a failed run and either an
      old source report without a trigger header or no report.
    - Expect trigger preparation configured before identity validation and summary publication.
    - Run the step with bash. Expect the prepared header first; append the old report unchanged if
      present, or show Build report unavailable.
    """
    workflow = read_yaml(".github/workflows/ci.yml")
    steps = workflow["jobs"]["job"]["steps"]
    prepare = next(step for step in steps if step.get("name") == "Prepare build trigger")
    validate = next(step for step in steps if step.get("name") == "Validate explicit job identity")
    publish = next(step for step in steps if step.get("name") == "Publish build summary")
    assert steps.index(prepare) < steps.index(validate) < steps.index(publish)
    runner = tmp_path / "runner"
    runner.mkdir()
    header = "## Build trigger\n\nOriginal request\n\n"
    (runner / "ci-build-trigger.md").write_text(header)
    output = tmp_path / "run"
    report = output / "reports/summary.md"
    if has_report:
        report.parent.mkdir(parents=True)
        report.write_text("Old source report\n")
    summary = tmp_path / "summary.md"
    for key, value in {
        "RUNNER_TEMP": str(runner),
        "RUN_OUTPUT": str(output),
        "GITHUB_STEP_SUMMARY": str(summary),
        "BUILD_OUTCOME": "failure",
        "GITHUB_RUN_ID": "42",
        "GITHUB_RUN_ATTEMPT": "1",
    }.items():
        monkeypatch.setenv(key, value)
    subprocess.run(["bash", "-e", "-o", "pipefail", "-c", publish["run"]], check=True)
    assert summary.read_text().startswith(header)
    if has_report:
        assert report.read_text() == "Old source report\n"
        assert summary.read_text() == header + "Old source report\n"
    else:
        assert "Build report unavailable" in summary.read_text()
