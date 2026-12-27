"""
---
kind: tests
component: publication
purpose: "Test selective staging using actual files; no build tools or network."
tests:
  - ci/ci_tools/publication/pages/stage.py
  - ci/ci_tools/publication/pages/policy.py
context:
  architecture: ci/docs/architecture/publication.md
---
"""

# Build small retained output fixtures and stage them to temporary directories.
# Verify which artifact groups are selected, which files become public, and that
# invalid or incomplete producer evidence cannot create a publication.

import json

import pytest

from ci.ci_tools.publication.pages.policy import Publication
from ci.ci_tools.publication.pages.stage import stage_publication
from ci.ci_tools.storage.artifacts import wheel_manifest
from ci.ci_tools.storage.manifest import write_manifest
from ci.ci_tools.storage.run_record import LEGACY_TASKS

REV = "a" * 40
REPO = "owner/repo"


def fixture(root, request):
    root.mkdir()
    tasks = (
        list(LEGACY_TASKS)
        if request.profile == "full"
        else ["docs-build"]
        if request.profile == "documentation"
        else ["ci-unit"]
    )
    for name in (
        "products/ci/ci.whl",
        "products/library/lib.whl",
        "documentation/index.html",
        "logs/private.log",
    ):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(name)
    metadata = {
        "repository": REPO,
        "run_id": "42",
        "run_attempt": "1",
        "revision": REV,
        "source_state": "clean",
        "publication_policy": request.profile,
        "publication_environment": request.environment,
        "event": "pull_request" if request.pr else "push",
        "ref": f"refs/pull/{request.pr}/merge"
        if request.pr
        else f"refs/heads/{request.environment}",
        "private": "do not publish",
    }
    (root / "run.json").write_text(
        json.dumps(
            {
                "metadata": metadata,
                "passed": True,
                "plan": {"tasks": tasks},
                "results": [
                    {"task": t, "status": "passed", "exit_code": 0, "duration_s": 0.1}
                    for t in tasks
                ],
                "timing_s": {"total": 0.6},
                "wheels": wheel_manifest(root),
            }
        )
    )
    write_manifest(root)


def stage(root, output, request, revision=REV):
    return stage_publication(
        root, output, request, repository=REPO, run=42, attempt=1, revision=revision, run_number=12
    )


@pytest.mark.parametrize(
    "profile,groups",
    [
        ("report", ("report",)),
        ("documentation", ("report", "documentation")),
        ("full", ("report", "documentation", "products")),
    ],
)
def test_selective_artifact_names(profile, groups):
    """Select only the artifact groups for the requested publication profile and attempt.

    Scenario:
    - Choose test publication for PR 2, with report, documentation or full profile.
    - Ask for artifact names for run 42 attempt 1.
    - Expect destination test/pr-2 and the exact build-<group>-42-1 names: report, then
      documentation and products only when selected.
    """
    request = Publication("test", profile, 2)
    assert request.directory == "test/pr-2"
    assert request.artifact_names(42, 1) == tuple(f"build-{g}-42-1" for g in groups)


@pytest.mark.parametrize(
    "environment,profile,pr",
    [
        ("test", "report", 2),
        ("test", "documentation", 2),
        ("test", "full", 2),
        ("dev", "full", None),
        ("main", "full", None),
    ],
)
def test_only_selected_files_required(tmp_path, environment, profile, pr):
    """Stage the requested public files without including private diagnostic output.

    Scenario:
    - Create successful retained output with wheels, HTML and private logs; select TEST PR 2 or
      full DEV/MAIN.
    - Remove unselected artifact groups and stage the requested publication.
    - Expect index.html, documentation and downloads only if requested, no logs or raw run.json,
      and no private metadata in the public manifest.
    """
    import shutil

    request = Publication(environment, profile, pr)
    source, output = tmp_path / "source", tmp_path / "output"
    fixture(source, request)
    for group in ("documentation", "products", "logs"):
        if group not in request.groups:
            shutil.rmtree(source / group)
    stage(source, output, request)
    assert (output / "index.html").is_file()
    assert (output / "documentation").exists() == ("documentation" in request.groups)
    assert (output / "downloads").exists() == ("products" in request.groups)
    assert not (output / "logs").exists()
    assert not (output / "run.json").exists()
    assert "private" not in (output / "manifest.json").read_text()


@pytest.mark.parametrize(
    "failure", ["checksum", "missing", "stale", "traversal", "symlink", "wrong-pr"]
)
def test_invalid_evidence_never_staged(tmp_path, failure):
    """Refuse invalid publication evidence before creating a destination.

    Scenario:
    - Create a successful full TEST publication for PR 2. Modify a checksum-covered file, delete a
      wheel, request another revision/PR, add traversal or substitute a symlink.
    - Attempt to stage the publication.
    - Expect ValueError and no output directory.
    """
    request = Publication("test", "full", 2)
    source, output = tmp_path / "source", tmp_path / "output"
    fixture(source, request)
    revision = REV
    if failure == "checksum":
        (source / "documentation/index.html").write_text("changed")
    elif failure == "missing":
        (source / "products/ci/ci.whl").unlink()
    elif failure == "stale":
        revision = "b" * 40
    elif failure == "traversal":
        manifest = json.loads((source / "manifest.json").read_text())
        manifest["files"]["documentation/../escape"] = {}
        (source / "manifest.json").write_text(json.dumps(manifest))
    elif failure == "symlink":
        target = source / "documentation/index.html"
        target.unlink()
        target.symlink_to(source / "run.json")
    elif failure == "wrong-pr":
        request = Publication("test", "full", 3)
    with pytest.raises(ValueError):
        stage(source, output, request, revision)
    assert not output.exists()


@pytest.mark.parametrize(
    "environment,profile,pr",
    [
        ("dev", "report", None),
        ("test", "report", None),
        ("main", "full", 1),
        ("../dev", "full", None),
    ],
)
def test_invalid_destination(environment, profile, pr):
    """Reject unsupported publication environment, profile or PR combinations.

    Scenario:
    - Construct Publication with DEV/report, TEST without a PR, MAIN with a PR or ../dev as
      environment.
    - Expect ValueError for each unsupported destination/profile combination.
    """
    with pytest.raises(ValueError):
        Publication(environment, profile, pr)


@pytest.mark.parametrize("invalid", [False, True])
@pytest.mark.parametrize("request_file", ["ci/main-job.yml", "ci/jobs/main.yml", ".ci/main.yml"])
def test_native_main_publication(tmp_path, invalid, request_file):
    """Stage successful native MAIN output without fabricating task evidence.

    Scenario:
    - Create full MAIN retained files with native Woodpecker job.json and successful workflows,
      counts and manifest instead of legacy run.json.
    - Use a recognized MAIN request filename or the invalid job.yml name.
    - For recognized names expect native build metadata, public wheel and HTML, no synthetic tasks
      or raw job.json. For job.yml expect ValueError about complete MAIN and no output.
    """
    request = Publication("main", "full")
    source, output = tmp_path / "source", tmp_path / "output"
    fixture(source, request)
    metadata = json.loads((source / "run.json").read_text())["metadata"]
    (source / "run.json").unlink()
    evidence = {
        **metadata,
        "schema_version": 1,
        "engine": "woodpecker",
        "request_file": "job.yml" if invalid else request_file,
        "workflows": ["ci-pytest", "ci-behave", "library-pytest", "docs", "context", "packages"],
        "passed": True,
        "exit_code": 0,
        "duration_s": 1.0,
        "total_s": 1.2,
        "test_counts": {"passed": 10, "failed": 0, "errors": 0, "skipped": 0},
    }
    (source / "job.json").write_text(json.dumps(evidence))
    write_manifest(source)
    if invalid:
        with pytest.raises(ValueError, match="complete MAIN"):
            stage(source, output, request)
        assert not output.exists()
    else:
        public = stage(source, output, request)
        assert public["build"]["engine"] == "woodpecker"
        assert "tasks" not in public["build"]
        assert (output / "downloads/ci/ci.whl").is_file()
        assert (output / "documentation/index.html").is_file()
        assert not (output / "job.json").exists()
