"""Exercise partial updates and bounded run history with actual Git snapshots.

---
kind: tests
component: snapshot-content
purpose: "Exercise partial updates and bounded run history with actual Git snapshots."
context:
  architecture: ci/docs/architecture/publication.md
---
"""

import json
import subprocess
from datetime import datetime, timezone

import pytest

from ci.ci_tools.adapters.snapshot import update_snapshot
from ci.ci_tools.adapters.snapshot_content import apply_build, apply_pages, apply_run_attempt, remove_preview
from ci.ci_tools.planning.publication import Publication
from ci.ci_tools.reporting.artifacts import fingerprint


def git(root, *args):
    return subprocess.check_output(["git", *args], cwd=root,
                                   stderr=subprocess.PIPE, text=True).strip()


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
    manifest = {"schema_version": 1, "environment": request.environment,
                "profile": request.profile, "pr": request.pr,
                "run_number": number, "attempt": attempt, "run_id": number,
                "files": {name: fingerprint(root / name) for name in content}}
    (root / "manifest.json").write_text(json.dumps(manifest))
    return root


def test_independent_pages_and_preview_cleanup(remote, tmp_path):
    for i, request in enumerate((Publication("main", "full"), Publication("dev", "full"),
                                 Publication("test", "report", 1), Publication("test", "documentation", 2))):
        source = staged(tmp_path / f"stage-{i}", request)
        update_snapshot(str(remote), "gh-pages", lambda root: apply_pages(root, source, request))
    update_snapshot(str(remote), "gh-pages", lambda root: remove_preview(root, 1))
    listing = git(remote, "ls-tree", "-r", "--name-only", "gh-pages")
    assert "main/documentation/index.html" in listing
    assert "dev/downloads/ci/ci.whl" in listing
    assert "test/pr-2/documentation/index.html" in listing
    assert "test/pr-1/" not in listing
    assert "test/pr-1" not in git(remote, "show", "gh-pages:index.html")
    assert git(remote, "rev-list", "--count", "gh-pages") == "1"


def test_reuse_build_and_refuse_stale_replacement(remote, tmp_path):
    for name in ("main", "dev"):
        request = Publication(name, "full")
        source = staged(tmp_path / name, request, number=2)
        update_snapshot(str(remote), "build", lambda root: apply_build(root, source, request))
    request = Publication("dev", "full")
    old = staged(tmp_path / "old", request, number=1)
    first = git(remote, "rev-parse", "build")
    with pytest.raises(ValueError, match="newer"):
        update_snapshot(str(remote), "build", lambda root: apply_build(root, old, request))
    assert git(remote, "rev-parse", "build") == first
    assert git(remote, "show", "build:main/products/ci/ci.whl") == "main 2 1"
    assert git(remote, "show", "build:dev/products/library/lib.whl") == "dev 2 1"
    assert "dev/reports/" not in git(remote, "ls-tree", "-r", "--name-only", "build")


def test_failed_build_copy_never_replaces_ref(remote, tmp_path):
    request = Publication("dev", "full")
    first = staged(tmp_path / "first", request)
    commit = update_snapshot(str(remote), "build", lambda root: apply_build(root, first, request))
    changed = staged(tmp_path / "changed", request, number=2)
    (changed / "downloads/ci/ci.whl").write_text("corrupted")
    with pytest.raises(ValueError, match="checksum"):
        update_snapshot(str(remote), "build", lambda root: apply_build(root, changed, request))
    assert git(remote, "rev-parse", "build") == commit


def test_run_snapshots_are_independent(remote):
    now = datetime(2026, 12, 21, tzinfo=timezone.utc)
    first = {"repository": "owner/repo", "run_id": 2, "attempt": 1,
             "updated_at": now.isoformat(), "conclusion": "failure"}
    second = {**first, "attempt": 2, "conclusion": "success"}
    first_sha = update_snapshot(str(remote), "runs/2-1", lambda root: apply_run_attempt(root, first))
    update_snapshot(str(remote), "runs/2-2", lambda root: apply_run_attempt(root, second))
    assert git(remote, "rev-parse", "runs/2-1") == first_sha
    assert git(remote, "ls-tree", "-r", "--name-only", "runs/2-1") == "record.json"
    assert git(remote, "rev-list", "--count", "runs/2-2") == "1"
    assert json.loads(git(remote, "show", "runs/2-1:record.json")) == first
    with pytest.raises(ValueError, match="identity"):
        update_snapshot(str(remote), "runs/2-1", lambda root: apply_run_attempt(root, second))
    assert git(remote, "rev-parse", "runs/2-1") == first_sha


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
    from ci.ci_tools.adapters.snapshot_content import apply_context

    source = tmp_path / "source"
    context = source / "context"
    context.mkdir(parents=True)
    metadata = {"repository": "owner/repo", "revision": "abc", "source_state": "clean",
                "run_id": "1", "run_attempt": "1", "ref": "refs/heads/dev", "event": "push"}
    (source / "run.json").write_text(json.dumps({"metadata": metadata, "passed": True}))
    (context / "manifest.yml").write_text(yaml.safe_dump({
        "generator": "ci-context", "schema_version": 1, "source_revision": "abc",
        "source_state": "clean", "entry": "catalog.yml"}))
    (context / "catalog.yml").write_text("entries: []")
    (context / "README.md").write_text("# Navigation")

    def inventory():
        (source / "manifest.json").write_text(json.dumps({
            "schema_version": 1, "producer": metadata, "passed": True,
            "files": {"run.json": fingerprint(source / "run.json")},
            "context_files": {p.relative_to(source).as_posix(): fingerprint(p)
                              for p in context.iterdir()}}))

    inventory()
    root = tmp_path / "published"
    root.mkdir()
    args = dict(repository="owner/repo", branch="dev", revision="abc",
                run=1, attempt=1, run_number=1)
    apply_context(root, source, **args)
    assert (root / "README.md").read_text() == "# Navigation"
    (context / "unexpected.txt").write_text("not allowed")
    inventory()
    with pytest.raises(ValueError, match="Unexpected context file"):
        apply_context(root, source, **args)
    assert (root / "README.md").read_text() == "# Navigation"
