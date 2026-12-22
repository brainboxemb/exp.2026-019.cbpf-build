"""Verify artifact reuse with actual filesystem operations and no build processes.

---
kind: tests
component: stage
purpose: "Verify artifact reuse with actual filesystem operations and no build processes."
context:
  architecture: ci/docs/architecture/publication.md
---
"""

import json
from unittest.mock import patch

import pytest

from ci.ci_tools.adapters.stage import stage
from ci.ci_tools.model import BuildPlan, BuildRequest, BuildResult, Scope, Status, Task, TaskResult
from ci.ci_tools.reporting.recorder import RunRecorder


@pytest.fixture
def successful_run(tmp_path):
    recorder = RunRecorder(tmp_path / "run")
    for group, content in (("ci", b"ci wheel"), ("library", b"library wheel")):
        file = recorder.output / "products" / group / "fixture.whl"
        file.parent.mkdir(parents=True)
        file.write_bytes(content)
    plan = BuildPlan(tuple(Task))
    result = BuildResult(tuple(TaskResult(task, Status.PASSED, 0.1, 0) for task in plan.tasks))
    recorder.finish(BuildRequest(Scope.ALL), plan, result, 0.01, 0.5, 0.51,
                    {"revision": "rev", "source_state": "clean", "run_id": "42"})
    return recorder.output


def test_reuse_verified_files_without_processes(successful_run, tmp_path):
    target = tmp_path / "stage"
    with patch("subprocess.run") as process:
        result = stage(successful_run, target, "rev")
    process.assert_not_called()
    assert result["action"] == "reuse-existing-wheels"
    assert result["producer"]["run_id"] == "42"
    for name in result["wheels"]:
        assert (target / name).read_bytes() == (successful_run / name).read_bytes()
    assert (target / "run.json").read_bytes() == (successful_run / "run.json").read_bytes()
    assert json.loads((target / "stage.json").read_text()) == result


@pytest.mark.parametrize("change", ["wrong_revision", "dirty", "failed", "partial",
                                    "task_failed", "tampered", "missing"])
def test_invalid_result_never_stages(successful_run, tmp_path, change):
    path = successful_run / "run.json"
    report = json.loads(path.read_text())
    revision = "rev"
    if change == "wrong_revision":
        revision = "other"
    elif change == "dirty":
        report["metadata"]["source_state"] = "dirty"
    elif change == "failed":
        report["passed"] = False
    elif change == "partial":
        report["plan"]["tasks"] = ["library-build", "library-test"]
    elif change == "task_failed":
        report["results"][0]["status"] = "failed"
    elif change == "tampered":
        (successful_run / "products/ci/fixture.whl").write_bytes(b"changed")
    elif change == "missing":
        (successful_run / "products/library/fixture.whl").unlink()
    path.write_text(json.dumps(report))
    target = tmp_path / "stage"
    with pytest.raises(ValueError):
        stage(successful_run, target, revision)
    assert not target.exists()


def test_existing_destination_is_not_overwritten(successful_run, tmp_path):
    target = tmp_path / "stage"
    target.mkdir()
    with pytest.raises(FileExistsError):
        stage(successful_run, target, "rev")
