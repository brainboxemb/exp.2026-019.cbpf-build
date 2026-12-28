"""
---
kind: tests
component: job
purpose: Check native workflow output markers using the actual shell helper.
tests:
  - ci/ci_tools/storage/workflow_evidence.py
context:
  architecture: ci/docs/architecture/job.md
  requirements: ci/docs/design/job.yml
---
"""

import subprocess
from pathlib import Path

import pytest


@pytest.mark.parametrize("code", [0, 7])
def test_native_workflow_marker_uses_actual_shell_exit(tmp_path, code, monkeypatch):
    """job-05: Record actual workflow exit status independently of the aggregate job."""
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
