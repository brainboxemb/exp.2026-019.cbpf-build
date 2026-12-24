"""
---
kind: tests
component: snapshot-content
purpose: "Exercise partial updates and bounded run history with actual Git snapshots."
tests:
  - ci/ci_tools/storage/snapshot/build.py
  - ci/ci_tools/storage/snapshot/context.py
  - ci/ci_tools/publication/pages/snapshot.py
context:
  architecture: ci/docs/architecture/publication.md
---
"""

import json
import subprocess

import pytest

from ci.ci_tools.publication.pages.policy import Publication
from ci.ci_tools.publication.pages.snapshot import apply_pages, remove_preview
from ci.ci_tools.storage.artifacts import fingerprint
from ci.ci_tools.storage.snapshot.build import apply_build_output
from ci.ci_tools.storage.snapshot.git import update_snapshot


def git(root, *args):
    return subprocess.check_output(
        ["git", *args], cwd=root, stderr=subprocess.PIPE, text=True
    ).strip()


@pytest.fixture
def remote(tmp_path):
    path = tmp_path / "remote.git"
    git(tmp_path, "init", "--bare", str(path))
    return path


def staged(root, request, number=1, attempt=1):
    root.mkdir()
    names = ["index.html", "tests/index.html", "reports/index.html"]
    content = []
    if "documentation" in request.groups:
        content.append("documentation/index.html")
    if "products" in request.groups:
        content += ["downloads/ci/ci.whl", "downloads/library/lib.whl"]
    for name in names + content:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"{request.directory} {number} {attempt}")
    manifest = {
        "schema_version": 1,
        "environment": request.environment,
        "profile": request.profile,
        "pr": request.pr,
        "run_number": number,
        "attempt": attempt,
        "run_id": number,
        "files": {name: fingerprint(root / name) for name in content},
    }
    (root / "manifest.json").write_text(json.dumps(manifest))
    return root


def test_independent_pages_and_preview_cleanup(remote, tmp_path):
    for i, request in enumerate(
        (
            Publication("main", "full"),
            Publication("dev", "full"),
            Publication("test", "report", 1),
            Publication("test", "documentation", 2),
        )
    ):
        source = staged(tmp_path / f"stage-{i}", request)
        update_snapshot(
            str(remote),
            "gh-pages",
            lambda root, source=source, request=request: apply_pages(root, source, request),
        )
    update_snapshot(str(remote), "gh-pages", lambda root: remove_preview(root, 1))
    listing = git(remote, "ls-tree", "-r", "--name-only", "gh-pages")
    assert "main/documentation/index.html" in listing
    assert "dev/downloads/ci/ci.whl" in listing
    assert "test/pr-2/documentation/index.html" in listing
    assert "test/pr-1/" not in listing
    assert "test/pr-1" not in git(remote, "show", "gh-pages:index.html")
    assert git(remote, "rev-list", "--count", "gh-pages") == "1"


def test_build_output_replaces_everything_without_history(remote, tmp_path):
    """hosted-publication-01: New output entirely replaces one target, including failed builds."""
    src = tmp_path / "source"
    src.mkdir()
    (src / "old.txt").write_text("old")
    record = {
        "repository": "owner/repo",
        "target": "build/dev",
        "run_number": 2,
        "attempt": 1,
        "run_id": 42,
        "head_sha": "a" * 40,
        "conclusion": "success",
        "output_evidence": "verified",
    }
    first = update_snapshot(
        str(remote), "build/dev", lambda root: apply_build_output(root, src, record)
    )
    other = {**record, "target": "build/main"}
    other_sha = update_snapshot(
        str(remote), "build/main", lambda root: apply_build_output(root, src, other)
    )
    (src / "old.txt").unlink()
    (src / "failure.log").write_text("failed")
    newer = {**record, "run_number": 3, "run_id": 43, "conclusion": "failure"}
    second = update_snapshot(
        str(remote), "build/dev", lambda root: apply_build_output(root, src, newer)
    )
    assert first != second
    assert git(remote, "rev-list", "--count", "build/dev") == "1"
    assert git(remote, "ls-tree", "-r", "--name-only", "build/dev").splitlines() == [
        "failure.log",
        "record.json",
    ]
    assert git(remote, "rev-parse", "build/main") == other_sha
    with pytest.raises(ValueError, match="newer"):
        update_snapshot(
            str(remote), "build/dev", lambda root: apply_build_output(root, src, record)
        )
    assert git(remote, "rev-parse", "build/dev") == second
    assert (
        update_snapshot(str(remote), "build/dev", lambda root: apply_build_output(root, src, newer))
        == second
    )


def test_incomplete_recovery_does_not_erase_verified_snapshot(remote, tmp_path):
    """hosted-publication-04: Missing artifacts cannot erase the same verified attempt."""
    src = tmp_path / "source"
    src.mkdir()
    record = {
        "repository": "owner/repo",
        "target": "build/dev",
        "run_number": 2,
        "attempt": 1,
        "run_id": 42,
        "head_sha": "a" * 40,
        "conclusion": "success",
        "output_evidence": "verified",
    }
    (src / "job.json").write_text("{}")
    first = update_snapshot(
        str(remote), "build/dev", lambda root: apply_build_output(root, src, record)
    )
    with pytest.raises(ValueError, match="erase"):
        update_snapshot(
            str(remote),
            "build/dev",
            lambda root: apply_build_output(
                root, src, {**record, "output_evidence": "unavailable"}
            ),
        )
    assert git(remote, "rev-parse", "build/dev") == first


def test_older_page_attempt_cannot_replace_newer_attempt(remote, tmp_path):
    request = Publication("test", "report", 1)
    newer = staged(tmp_path / "new", request, number=2, attempt=2)
    first = update_snapshot(str(remote), "gh-pages", lambda root: apply_pages(root, newer, request))
    older = staged(tmp_path / "old", request, number=2, attempt=1)
    with pytest.raises(ValueError, match="newer"):
        update_snapshot(str(remote), "gh-pages", lambda root: apply_pages(root, older, request))
    assert git(remote, "rev-parse", "gh-pages") == first


def test_context_readme_publication(tmp_path):
    """The publisher accepts the generator's root README, but not arbitrary files."""
    import yaml

    from ci.ci_tools.storage.snapshot.context import apply_context

    source = tmp_path / "source"
    context = source / "context"
    context.mkdir(parents=True)
    metadata = {
        "repository": "owner/repo",
        "revision": "abc",
        "source_state": "clean",
        "run_id": "1",
        "run_attempt": "1",
        "ref": "refs/heads/dev",
        "event": "push",
    }
    (source / "run.json").write_text(json.dumps({"metadata": metadata, "passed": True}))
    (context / "manifest.yml").write_text(
        yaml.safe_dump(
            {
                "generator": "ci-context",
                "schema_version": 1,
                "source_revision": "abc",
                "source_state": "clean",
                "entry": "catalog.yml",
            }
        )
    )
    (context / "catalog.yml").write_text("entries: []")
    (context / "README.md").write_text("# Navigation")

    def inventory():
        (source / "manifest.json").write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "producer": metadata,
                    "passed": True,
                    "files": {"run.json": fingerprint(source / "run.json")},
                    "context_files": {
                        p.relative_to(source).as_posix(): fingerprint(p) for p in context.iterdir()
                    },
                }
            )
        )

    inventory()
    if schema == 5:
        (context / "design.yml").write_text("products: {}")
    root = tmp_path / "published"
    root.mkdir()
    args = dict(
        repository="owner/repo", branch="dev", revision="abc", run=1, attempt=1, run_number=1
    )
    apply_context(root, source, **args)
    assert (root / "README.md").read_text() == "# Navigation"
    (context / "unexpected.txt").write_text("not allowed")
    inventory()
    with pytest.raises(ValueError, match="Unexpected context file"):
        apply_context(root, source, **args)
    assert (root / "README.md").read_text() == "# Navigation"


@pytest.mark.parametrize("schema", [2, 3])
def test_functional_context_replaces_previous_layout(tmp_path, schema):
    """context-03: Publish a functional schema, replace old output, and refuse legacy paths."""
    import yaml

    from ci.ci_tools.storage.manifest import write_manifest
    from ci.ci_tools.storage.snapshot.context import apply_context

    manifest_name = "_manifest.yml" if schema == 3 else "manifest.yml"
    catalog_name = "_catalog.yml" if schema == 3 else "catalog.yml"
    source = tmp_path / "source"
    context = source / "context"
    (context / "ci/modules").mkdir(parents=True)
    metadata = {
        "repository": "owner/repo",
        "revision": "abc",
        "source_state": "clean",
        "run_id": "2",
        "run_attempt": "1",
        "ref": "refs/heads/dev",
        "event": "push",
    }
    (source / "run.json").write_text(json.dumps({"metadata": metadata, "passed": True}))
    (context / manifest_name).write_text(
        yaml.safe_dump(
            {
                "generator": "ci-context",
                "schema_version": schema,
                "source_revision": "abc",
                "source_state": "clean",
                "entry": catalog_name,
            }
        )
    )
    (context / catalog_name).write_text("products: []")
    (context / "ci" / catalog_name).write_text("product: ci")
    (context / "ci/modules/job.yml").write_text("component: job")
    root = tmp_path / "published"
    (root / "tree").mkdir(parents=True)
    (root / "tree/old.yml").write_text("old")
    (root / "manifest.yml").write_text(
        yaml.safe_dump(
            {
                "generator": "ci-context",
                "schema_version": 1,
                "publication": {"branch": "dev", "run_number": 1, "attempt": 1},
            }
        )
    )
    args = dict(
        repository="owner/repo", branch="dev", revision="abc", run=2, attempt=1, run_number=2
    )
    write_manifest(source)
    apply_context(root, source, **args)
    assert not (root / "tree").exists()
    assert (root / "ci/modules/job.yml").read_text() == "component: job"
    assert yaml.safe_load((root / manifest_name).read_text())["schema_version"] == schema

    (context / "tree").mkdir()
    (context / "tree/old.yml").write_text("not allowed in schema 2")
    write_manifest(source)
    with pytest.raises(ValueError, match="Unexpected context file"):
        apply_context(root, source, **args)
    assert (root / "ci/modules/job.yml").read_text() == "component: job"


@pytest.mark.parametrize("schema", [4, 5])
def test_flat_context_snapshot_requires_exact_inventory(tmp_path, schema):
    """context-03: Publish only the flat navigation files of the declared schema."""
    import yaml

    from ci.ci_tools.storage.manifest import write_manifest
    from ci.ci_tools.storage.snapshot.context import apply_context

    source = tmp_path / "source"
    context = source / "context"
    context.mkdir(parents=True)
    metadata = {
        "repository": "owner/repo",
        "revision": "abc",
        "source_state": "clean",
        "run_id": "2",
        "run_attempt": "1",
        "ref": "refs/heads/dev",
        "event": "push",
    }
    (source / "run.json").write_text(json.dumps({"metadata": metadata, "passed": True}))
    (context / "_manifest.yml").write_text(
        yaml.safe_dump(
            {
                "generator": "ci-context",
                "schema_version": schema,
                "source_revision": "abc",
                "source_state": "clean",
                "entry": "_catalog.yml",
            }
        )
    )
    for name in ("_catalog", "use-cases", "requirements", "architecture", "modules", "tests"):
        (context / (name + ".yml")).write_text("products: {}")
    if schema == 5:
        (context / "design.yml").write_text("products: {}")
    root = tmp_path / "published"
    root.mkdir()
    args = dict(
        repository="owner/repo", branch="dev", revision="abc", run=2, attempt=1, run_number=2
    )
    write_manifest(source)
    apply_context(root, source, **args)
    expected = {
        "_catalog.yml",
        "_manifest.yml",
        "architecture.yml",
        "modules.yml",
        "requirements.yml",
        "tests.yml",
        "use-cases.yml",
    }
    if schema == 5:
        expected.add("design.yml")
    assert {p.name for p in root.iterdir()} == expected
    assert yaml.safe_load((root / "_manifest.yml").read_text())["schema_version"] == schema
    (context / "extra.yml").write_text("unwanted: true")
    write_manifest(source)
    with pytest.raises(ValueError, match="context inventory"):
        apply_context(root, source, **args)
    assert not (root / "extra.yml").exists()
    (context / "extra.yml").unlink()
    (context / "tests.yml").unlink()
    write_manifest(source)
    with pytest.raises(ValueError, match="context inventory"):
        apply_context(root, source, **args)
    assert (root / "tests.yml").exists()
