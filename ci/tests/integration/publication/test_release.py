"""
---
kind: tests
component: release
purpose: Exercise release downloads and wheel staging through the external GitHub CLI boundary.
tests: [ci/ci_tools/publication/release/operation.py, ci/ci_tools/storage/artifact_download.py]
context:
  architecture: ci/docs/architecture/publication.md
---
"""

# Retain old combined and split build artifacts, including historical job names.
# Download through the production artifact code and stage actual wheel files.
# The shared mock CI environment intercepts only external GitHub requests.

import json
from zipfile import ZipFile

import pytest

from ci.ci_tools.publication.release.operation import ReleaseOperation, release
from ci.ci_tools.reporting.recorder import RunRecorder
from ci.ci_tools.storage.artifacts import wheel_manifest
from ci.ci_tools.storage.manifest import write_manifest
from ci.ci_tools.storage.run_record import LEGACY_TASKS


@pytest.fixture
def artifact(mock_ci):
    recorder = RunRecorder(mock_ci.root / "artifact")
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
                    "revision": mock_ci.revision,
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


def expect_main(mock_ci):
    """Supply a completed older MAIN run and its native jobs."""
    endpoint = f"repos/{mock_ci.repository}/actions/runs/42/attempts/1"
    mock_ci.expect_gh("api", endpoint, response=mock_ci.completed_run(branch="main"))
    mock_ci.expect_gh(
        "api",
        endpoint + "/jobs?per_page=100",
        response={"jobs": [{"name": "Build and test", "steps": []}], "total_count": 1},
    )


def expect_draft(mock_ci, output, notes, artifact, *, annotated=False):
    """Register an existing real local tag and the exact expected draft assets."""
    repo, rev = mock_ci.repository, mock_ci.revision
    work = mock_ci.checkout
    tag = "v0.1.0"
    if annotated:
        mock_ci.git(work, "tag", "-a", tag, rev, "-m", "Release")
        tag_sha = mock_ci.git(work, "rev-parse", tag)
        mock_ci.expect_gh(
            "api",
            f"repos/{repo}/git/ref/tags/{tag}",
            response={"object": {"type": "tag", "sha": tag_sha}},
        )
        mock_ci.expect_gh(
            "api",
            f"repos/{repo}/git/tags/{tag_sha}",
            response={"object": {"type": "commit", "sha": rev}},
        )
    else:
        mock_ci.git(work, "tag", tag, rev)
        mock_ci.expect_gh(
            "api",
            f"repos/{repo}/git/ref/tags/{tag}",
            response={"object": {"type": "commit", "sha": rev}},
        )
    files = [*wheel_manifest(artifact), "run.json", "stage.json"]
    staged = output / "staged"

    def create():
        assert notes.read_text() == "Test release"
        for name in files:
            assert (staged / name).is_file()
            if name != "stage.json":
                assert (staged / name).read_bytes() == (artifact / name).read_bytes()
        return b"https://github.com/owner/repo/releases/tag/v0.1.0\n"

    mock_ci.expect_gh(
        "release",
        "create",
        tag,
        "--repo",
        repo,
        "--verify-tag",
        "--draft",
        "--notes-file",
        str(notes),
        *(str(staged / name) for name in files),
        response=create,
    )


def legacy_downloads(mock_ci):
    """Return actual combined-artifact requests made by the release code."""
    return [call for call in mock_ci.gh_calls if call[:2] == ("run", "download")]


def draft_requests(mock_ci):
    return [call for call in mock_ci.gh_calls if call[:2] == ("release", "create")]


def zip_downloads(mock_ci):
    return [call[1] for call in mock_ci.gh_calls if call[-1].endswith("/zip")]


def test_prepare_downloads_and_stages_without_writing_github(mock_ci, artifact):
    """Prepare the exact retained wheels and release report without creating a GitHub release."""
    expect_main(mock_ci)
    mock_ci.expect_legacy_download(artifact)
    output = mock_ci.root / "release"
    report = release(mock_ci.repository, 42, 1, mock_ci.revision, "v0.1.0", output)
    assert report["status"] == "prepared", report
    assert len(legacy_downloads(mock_ci)) == 1
    assert not draft_requests(mock_ci)
    assert len(report["wheels"]) == 2
    assert json.loads((output / "release.json").read_text()) == report
    for name in report["wheels"]:
        assert (output / "staged" / name).read_bytes() == (artifact / name).read_bytes()
    assert not mock_ci.native_calls


def test_draft_requires_exact_tag_and_notes(mock_ci, artifact):
    """Create a draft only with the verified annotated tag, version and release notes."""
    expect_main(mock_ci)
    mock_ci.expect_legacy_download(artifact)
    notes = mock_ci.root / "notes.md"
    notes.write_text("Test release")
    output = mock_ci.root / "release"
    expect_draft(mock_ci, output, notes, artifact, annotated=True)
    report = release(
        mock_ci.repository, 42, 1, mock_ci.revision, "v0.1.0", output, draft=True, notes=notes
    )
    assert report["status"] == "draft", report
    assert len(legacy_downloads(mock_ci)) == len(draft_requests(mock_ci)) == 1
    assert draft_requests(mock_ci)[0][:3] == ("release", "create", "v0.1.0")
    assert not mock_ci.native_calls


def test_wrong_version_never_drafts(mock_ci, artifact):
    """Refuse a mismatched release version before creating a draft."""
    expect_main(mock_ci)
    mock_ci.expect_legacy_download(artifact)
    notes = mock_ci.root / "notes.md"
    notes.write_text("Test release")
    report = release(
        mock_ci.repository,
        42,
        1,
        mock_ci.revision,
        "v0.2.0",
        mock_ci.root / "release",
        draft=True,
        notes=notes,
    )
    assert report["status"] == "failed"
    assert report["error"] == "Release tag must match the built library version"
    assert len(legacy_downloads(mock_ci)) == 1
    assert not draft_requests(mock_ci)
    assert not mock_ci.native_calls


def test_split_artifact_preparation_only_fetches_report_and_products(mock_ci, artifact):
    """Download only the exact report and product groups needed for release preparation."""
    expect_main(mock_ci)
    ids = mock_ci.retain_artifacts(artifact)
    report = release(
        mock_ci.repository, 42, 1, mock_ci.revision, "v0.1.0", mock_ci.root / "release"
    )
    assert report["status"] == "prepared", report
    assert [item["name"] for item in report["artifacts"]] == [
        "build-report-42-1",
        "build-products-42-1",
    ]
    assert zip_downloads(mock_ci) == [
        f"repos/{mock_ci.repository}/actions/artifacts/{ids[group]}/zip"
        for group in ("report", "products")
    ]
    assert not legacy_downloads(mock_ci) and not draft_requests(mock_ci)


@pytest.mark.parametrize("request_file", ["ci/main-job.yml", "ci/jobs/main.yml", ".ci/main.yml"])
def test_native_main_release(mock_ci, artifact, request_file):
    """Read the exact native job record and verify retained wheel hashes."""
    (artifact / "run.json").unlink()
    evidence = {
        "schema_version": 1,
        "engine": "woodpecker",
        "request_file": request_file,
        "repository": mock_ci.repository,
        "ref": "refs/heads/main",
        "event": "workflow_dispatch",
        "revision": mock_ci.revision,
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
    expect_main(mock_ci)
    ids = mock_ci.retain_artifacts(artifact)
    output = mock_ci.root / "release"
    report = release(mock_ci.repository, 42, 1, mock_ci.revision, "v0.1.0", output)
    assert report["status"] == "prepared", report
    assert (output / "staged/job.json").read_bytes() == (artifact / "job.json").read_bytes()
    assert (output / "staged/manifest.json").read_bytes() == (
        artifact / "manifest.json"
    ).read_bytes()
    assert len(report["wheels"]) == 2
    assert zip_downloads(mock_ci) == [
        f"repos/{mock_ci.repository}/actions/artifacts/{ids[group]}/zip"
        for group in ("report", "products")
    ]
    assert not draft_requests(mock_ci)


def test_release_operations_keep_modes_and_outputs_separate(mock_ci, artifact):
    """Prepare and draft objects must not share notes, output directories or modes."""
    expect_main(mock_ci)
    mock_ci.expect_legacy_download(artifact)
    notes = mock_ci.root / "notes.md"
    notes.write_text("Test release")
    repo, rev = mock_ci.repository, mock_ci.revision
    prepared = ReleaseOperation(repo, 42, 1, rev, "v0.1.0", mock_ci.root / "prepared")
    draft = ReleaseOperation(
        repo, 42, 1, rev, "v0.1.0", mock_ci.root / "draft", draft=True, notes=notes
    )
    expect_draft(mock_ci, draft.output, notes, artifact)
    first = prepared.run()
    second = draft.run()
    assert first["status"] == "prepared", first
    assert second["status"] == "draft", second
    assert len(legacy_downloads(mock_ci)) == 2
    (request,) = draft_requests(mock_ci)
    assert str(notes) in request
    assert str(draft.output / "staged/run.json") in request
    assert str(prepared.output / "staged/run.json") not in request
    assert json.loads((prepared.output / "release.json").read_text()) == first
    assert json.loads((draft.output / "release.json").read_text()) == second
