"""
---
kind: tests
component: release
purpose: "Exercise release preparation with mocked GitHub reads and actual wheel staging."
tests:
  - ci/ci_tools/publication/release/operation.py
context:
  architecture: ci/docs/architecture/publication.md
---
"""

# Prepare releases using simulated GitHub run/tag responses and retained wheel files.
# Check the staged files, exact MAIN revision, version and tag; verify that prepare
# never creates a draft and that invalid evidence cannot request a release.

import json
import shutil
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from zipfile import ZipFile

import pytest

from ci.ci_tools.publication.release.operation import (
    ReleaseOperation,
    release,
    verify_run,
    verify_tag,
)
from ci.ci_tools.reporting.recorder import RunRecorder
from ci.ci_tools.storage.artifacts import wheel_manifest
from ci.ci_tools.storage.run_record import LEGACY_TASKS

REPO = "owner/repo"
REV = "a" * 40


def successful_main(**overrides):
    return {
        "id": 42,
        "run_attempt": 1,
        "head_sha": REV,
        "head_branch": "main",
        "event": "push",
        "status": "completed",
        "conclusion": "success",
        "path": ".github/workflows/ci.yml",
        "repository": {"full_name": REPO},
        "head_repository": {"full_name": REPO},
        **overrides,
    }


def legacy_jobs():
    return {"jobs": [{"name": "Build and test", "steps": []}], "total_count": 1}


def api_for_run(**changes):
    return lambda *args: legacy_jobs() if "/jobs?" in args[-1] else successful_main(**changes)


@pytest.fixture(autouse=True)
def legacy_artifact_by_default(monkeypatch):
    """Existing tests exercise the legacy single-artifact path."""
    monkeypatch.setattr(
        "ci.ci_tools.publication.release.operation.find_artifact", lambda *args: None
    )


@pytest.fixture
def artifact(tmp_path):
    recorder = RunRecorder(tmp_path / "artifact")
    for group in ("ci", "library"):
        wheel = recorder.output / "products" / group / "fixture-0.1.0-py3-none-any.whl"
        wheel.parent.mkdir(parents=True)
        with ZipFile(wheel, "w") as archive:
            archive.writestr("fixture-0.1.0.dist-info/METADATA", "Name: fixture\nVersion: 0.1.0\n")
    # Retained schema-1 evidence must remain readable after removing its executor.
    (recorder.output / "run.json").write_text(
        json.dumps(
            {
                "metadata": {
                    "revision": REV,
                    "source_state": "clean",
                    "run_id": "42",
                    "run_attempt": "1",
                },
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


@pytest.mark.parametrize(
    "changes",
    [
        {"event": "pull_request"},
        {"head_branch": "dev"},
        {"conclusion": "failure"},
        {"run_attempt": 2},
        {"head_sha": "b" * 40},
        {"status": "in_progress"},
        {"head_repository": {"full_name": "other/repo"}},
    ],
)
def test_wrong_run_is_refused(changes):
    """Refuse release evidence that does not identify a valid permanent MAIN run.

    Scenario:
    - Mock successful MAIN run 42 attempt 1 at REV, varying event, branch, conclusion, attempt,
      SHA, completion state or head repository to an invalid value.
    - Verify it as the producer of a release.
    - Expect ValueError identifying the permanent MAIN requirement.
    """
    with (
        patch(
            "ci.ci_tools.publication.release.operation.gh_json",
            side_effect=api_for_run(**changes),
        ),
        pytest.raises(ValueError, match="permanent MAIN"),
    ):
        verify_run(REPO, 42, 1, REV)


def download_stub(artifact, calls):
    def run(argv, **kwargs):
        calls.append(argv)
        if argv[:3] == ["gh", "run", "download"]:
            assert argv[argv.index("--name") + 1] == "build-evidence-42-1"
            shutil.copytree(artifact, Path(argv[argv.index("--dir") + 1]), dirs_exist_ok=True)
            return SimpleNamespace(stdout="")
        assert argv[:3] == ["gh", "release", "create"]
        assert "--draft" in argv and "--verify-tag" in argv
        return SimpleNamespace(stdout="https://github.com/owner/repo/releases/tag/v0.1.0\n")

    return run


def test_prepare_downloads_and_stages_without_writing_github(tmp_path, artifact):
    """Prepare the exact retained wheels and release report without creating a GitHub release.

    Scenario:
    - Supply two retained version 0.1.0 wheels and successful MAIN run 42/1 at REV. Mock GitHub
      reads and artifact download.
    - Prepare release v0.1.0 without draft mode.
    - Expect prepared status, exactly the download command, two wheels and release.json equal to
      the returned report.
    """
    calls = []
    output = tmp_path / "release"
    with (
        patch("ci.ci_tools.publication.release.operation.gh_json", side_effect=api_for_run()),
        patch(
            "ci.ci_tools.publication.release.operation.subprocess.run",
            side_effect=download_stub(artifact, calls),
        ),
    ):
        report = release(REPO, 42, 1, REV, "v0.1.0", output)
    assert report["status"] == "prepared"
    assert len(calls) == 1
    assert len(report["wheels"]) == 2
    assert json.loads((output / "release.json").read_text()) == report


def test_draft_requires_exact_tag_and_notes(tmp_path, artifact):
    """Create a draft only with the verified tag, version and release notes.

    Scenario:
    - Supply version 0.1.0 wheels, notes.md and a successful MAIN run. Mock an annotated v0.1.0 tag
      resolving to REV.
    - Request a draft release.
    - Expect draft status, download followed by gh release create v0.1.0 with --draft and
      --verify-tag, as checked by the subprocess substitute.
    """
    calls = []
    notes = tmp_path / "notes.md"
    notes.write_text("Test release")
    with (
        patch(
            "ci.ci_tools.publication.release.operation.gh_json",
            side_effect=[
                successful_main(),
                legacy_jobs(),
                {"object": {"type": "tag", "sha": "b" * 40}},
                {"object": {"type": "commit", "sha": REV}},
            ],
        ),
        patch(
            "ci.ci_tools.publication.release.operation.subprocess.run",
            side_effect=download_stub(artifact, calls),
        ),
    ):
        report = release(REPO, 42, 1, REV, "v0.1.0", tmp_path / "release", draft=True, notes=notes)
    assert report["status"] == "draft"
    assert len(calls) == 2
    assert calls[-1][:4] == ["gh", "release", "create", "v0.1.0"]


def test_wrong_version_never_drafts(tmp_path, artifact):
    """Refuse a mismatched release version before creating a draft.

    Scenario:
    - Supply version 0.1.0 wheels and request a draft tagged v0.2.0 with notes.
    - Simulate the successful MAIN run and download.
    - Expect failed status and only the download command, not release creation.
    """
    calls = []
    notes = tmp_path / "notes.md"
    notes.write_text("Test release")
    with (
        patch("ci.ci_tools.publication.release.operation.gh_json", side_effect=api_for_run()),
        patch(
            "ci.ci_tools.publication.release.operation.subprocess.run",
            side_effect=download_stub(artifact, calls),
        ),
    ):
        report = release(REPO, 42, 1, REV, "v0.2.0", tmp_path / "release", draft=True, notes=notes)
    assert report["status"] == "failed"
    assert len(calls) == 1


def test_wrong_tag_target_is_refused():
    """Refuse a release tag that does not identify the expected source commit.

    Scenario:
    - Mock v0.1.0 resolving to SHA b repeated 40 times instead of REV.
    - Verify the tag against the expected MAIN commit.
    - Expect ValueError about the verified MAIN commit.
    """
    with (
        patch(
            "ci.ci_tools.publication.release.operation.gh_json",
            return_value={"object": {"type": "commit", "sha": "b" * 40}},
        ),
        pytest.raises(ValueError, match="verified MAIN commit"),
    ):
        verify_tag(REPO, "v0.1.0", REV)


def test_full_main_dispatch_is_eligible_for_release():
    """Accept a verified full MAIN workflow dispatch as release input.

    Scenario:
    - Mock successful MAIN run 42/1 with event workflow_dispatch and the legacy job listing.
    - Verify it against REV.
    - Expect the returned producer to retain event workflow_dispatch.
    """
    with patch(
        "ci.ci_tools.publication.release.operation.gh_json",
        side_effect=api_for_run(event="workflow_dispatch"),
    ):
        assert verify_run(REPO, 42, 1, REV)["event"] == "workflow_dispatch"


def test_split_artifact_preparation_only_fetches_report_and_products(
    tmp_path, artifact, monkeypatch
):
    """Download only the exact report and product groups needed for release preparation.

    Scenario:
    - Provide successful MAIN evidence and a simulated split artifact API for run 42/1.
    - Prepare v0.1.0 using substitute downloads that copy only report and product groups.
    - Expect prepared status, groups downloaded in order report/products, and two artifact entries.
    """
    from ci.ci_tools.publication.release import operation as module

    groups = []
    monkeypatch.setattr(module, "gh_json", api_for_run())
    monkeypatch.setattr(module, "find_artifact", lambda *args: {"id": 1})

    def download(repo, run, attempt, group, destination):
        groups.append(group)
        if group == "report":
            shutil.copyfile(artifact / "run.json", destination / "run.json")
        elif group == "products":
            shutil.copytree(artifact / "products", destination / "products")
        return {"name": f"build-{group}-42-1", "downloaded_bytes": 100}

    monkeypatch.setattr(module, "download_group", download)
    report = release(REPO, 42, 1, REV, "v0.1.0", tmp_path / "release")
    assert report["status"] == "prepared"
    assert groups == ["report", "products"]
    assert len(report["artifacts"]) == 2


@pytest.mark.parametrize("request_file", ["ci/main-job.yml", "ci/jobs/main.yml", ".ci/main.yml"])
def test_native_main_release(tmp_path, artifact, monkeypatch, request_file):
    """Read the exact native job record and verify retained wheel hashes.

    Scenario:
    - Replace legacy evidence with a successful native Woodpecker MAIN job and manifest, using each
      recognized current or historical MAIN request filename.
    - Mock run reads and split report/product downloads; prepare release v0.1.0 at REV.
    - Expect prepared status, staged/job.json and two wheels.
    """
    from ci.ci_tools.publication.release import operation as module
    from ci.ci_tools.storage.manifest import write_manifest

    (artifact / "run.json").unlink()
    evidence = {
        "schema_version": 1,
        "engine": "woodpecker",
        "request_file": request_file,
        "repository": REPO,
        "ref": "refs/heads/main",
        "event": "push",
        "revision": REV,
        "source_state": "clean",
        "run_id": "42",
        "run_attempt": "1",
        "workflows": ["ci-pytest", "ci-behave", "library-pytest", "docs", "context", "packages"],
        "passed": True,
        "exit_code": 0,
        "duration_s": 1.0,
        "total_s": 1.1,
    }
    (artifact / "job.json").write_text(json.dumps(evidence))
    write_manifest(artifact)
    monkeypatch.setattr(module, "gh_json", api_for_run())
    monkeypatch.setattr(module, "find_artifact", lambda *args: {"id": 1})

    def download(repo, run, attempt, group, destination):
        if group == "report":
            for name in ("job.json", "manifest.json"):
                shutil.copyfile(artifact / name, destination / name)
        else:
            shutil.copytree(artifact / group, destination / group)
        return {"name": group, "downloaded_bytes": 100}

    monkeypatch.setattr(module, "download_group", download)
    report = release(REPO, 42, 1, REV, "v0.1.0", tmp_path / "release")
    assert report["status"] == "prepared", report
    assert (tmp_path / "release/staged/job.json").is_file()
    assert len(report["wheels"]) == 2


def test_release_operations_keep_modes_and_outputs_separate(tmp_path, artifact):
    """Prepare and draft objects must not share notes, output directories or modes.

    Scenario:
    - Create a preparation-only operation and a draft operation for the same valid MAIN run/tag,
      with distinct output directories and notes only on the draft.
    - Mock downloads, tag verification and release creation, then run each operation.
    - Expect prepared and draft statuses, two downloads and one draft command referencing notes and
      the draft's staged/run.json only. Each saved release.json must match its own result.
    """
    calls = []
    notes = tmp_path / "notes.md"
    notes.write_text("Test release")
    prepared = ReleaseOperation(REPO, 42, 1, REV, "v0.1.0", tmp_path / "prepared")
    draft = ReleaseOperation(
        REPO, 42, 1, REV, "v0.1.0", tmp_path / "draft", draft=True, notes=notes
    )
    with (
        patch(
            "ci.ci_tools.publication.release.operation.gh_json",
            side_effect=[
                successful_main(),
                legacy_jobs(),
                successful_main(),
                legacy_jobs(),
                {"object": {"type": "commit", "sha": REV}},
            ],
        ),
        patch(
            "ci.ci_tools.publication.release.operation.subprocess.run",
            side_effect=download_stub(artifact, calls),
        ),
    ):
        first = prepared.run()
        second = draft.run()
    assert first["status"] == "prepared"
    assert second["status"] == "draft"
    assert len(calls) == 3
    assert calls[-1][:4] == ["gh", "release", "create", "v0.1.0"]
    assert str(notes) in calls[-1]
    assert str(draft.output / "staged/run.json") in calls[-1]
    assert str(prepared.output / "staged/run.json") not in calls[-1]
    assert json.loads((prepared.output / "release.json").read_text()) == first
    assert json.loads((draft.output / "release.json").read_text()) == second
