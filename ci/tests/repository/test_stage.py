"""
---
kind: tests
component: stage
purpose: "Verify artifact reuse with actual filesystem operations and no build processes."
tests:
  - ci/ci_tools/publication/release/stage.py
context:
  architecture: ci/docs/architecture/publication.md
---
"""

# Create small retained build fixtures and copy verified wheels to a new directory.
# Compare actual bytes and producer metadata, reject changed or invalid files,
# and ensure staging never rebuilds or overwrites an existing destination.

import json
from unittest.mock import patch

import pytest

from ci.ci_tools.publication.release.stage import stage
from ci.ci_tools.reporting.recorder import RunRecorder
from ci.ci_tools.storage.artifacts import wheel_manifest
from ci.ci_tools.storage.run_record import LEGACY_TASKS


@pytest.fixture
def successful_run(tmp_path):
    recorder = RunRecorder(tmp_path / "run")
    for group, content in (("ci", b"ci wheel"), ("library", b"library wheel")):
        file = recorder.output / "products" / group / "fixture.whl"
        file.parent.mkdir(parents=True)
        file.write_bytes(content)
    # Retained schema-1 evidence must remain readable after removing its executor.
    (recorder.output / "run.json").write_text(
        json.dumps(
            {
                "metadata": {"revision": "rev", "source_state": "clean", "run_id": "42"},
                "passed": True,
                "plan": {"tasks": list(LEGACY_TASKS)},
                "results": [
                    {"task": task, "status": "passed", "exit_code": 0, "duration_s": 0.1}
                    for task in LEGACY_TASKS
                ],
                "timing_s": {"total": 0.51},
                "wheels": wheel_manifest(recorder.output),
            }
        )
    )
    return recorder.output


def test_reuse_verified_files_without_processes(successful_run, tmp_path):
    """Reuse verified wheel bytes and original evidence without rebuilding.

    Scenario:
    - Create a successful retained legacy run for revision rev, run 42, containing two wheel files
      and original run.json.
    - Call stage for rev with subprocess.run mocked.
    - Expect no process call, reuse-existing-wheels, producer run 42, identical wheel and run.json
      bytes, and stage.json equal to the returned result.
    """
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


@pytest.mark.parametrize(
    "change", ["wrong_revision", "dirty", "failed", "partial", "task_failed", "tampered", "missing"]
)
def test_invalid_result_never_stages(successful_run, tmp_path, change):
    """Reject invalid retained results without creating release staging output.

    Scenario:
    - Start with a successful retained run; vary the expected revision, dirty checkout flag, failed
      or partial job, failed task, tampered wheel or missing wheel.
    - Call stage for the resulting request.
    - Expect ValueError and no staging destination.
    """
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
    """Refuse to replace an existing release staging destination.

    Scenario:
    - Create an empty staging directory before calling stage for the valid retained run.
    - Call stage using that destination.
    - Expect FileExistsError.
    """
    target = tmp_path / "stage"
    target.mkdir()
    with pytest.raises(FileExistsError):
        stage(successful_run, target, "rev")


@pytest.mark.parametrize("request_file", ["ci/main-job.yml", "ci/jobs/main.yml", ".ci/main.yml"])
def test_stage_native_job_and_reject_tampered_wheel(successful_run, tmp_path, request_file):
    """Reuse a native MAIN job's inventory without the old task model.

    Scenario:
    - Replace legacy run.json with successful native MAIN job.json, selecting packages with a
      recognized current or historical MAIN request filename.
    - Write the manifest and stage for rev; expect two wheels.
    - Alter the CI wheel after manifest creation and attempt staging again. Expect ValueError.
    """
    from ci.ci_tools.storage.manifest import write_manifest

    (successful_run / "run.json").unlink()
    evidence = {
        "schema_version": 1,
        "engine": "woodpecker",
        "request_file": request_file,
        "revision": "rev",
        "source_state": "clean",
        "workflows": ["packages"],
        "passed": True,
        "exit_code": 0,
        "duration_s": 0.1,
        "total_s": 0.2,
    }
    (successful_run / "job.json").write_text(json.dumps(evidence))
    write_manifest(successful_run)
    assert len(stage(successful_run, tmp_path / "native", "rev")["wheels"]) == 2
    (successful_run / "products/ci/fixture.whl").write_bytes(b"tampered")
    with pytest.raises(ValueError):
        stage(successful_run, tmp_path / "invalid", "rev")
