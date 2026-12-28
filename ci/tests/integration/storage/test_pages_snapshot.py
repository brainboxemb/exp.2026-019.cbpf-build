"""
---
kind: tests
component: pages-snapshot
purpose: Preserve independent website environments and reject stale publication attempts.
tests:
  - ci/ci_tools/publication/pages/snapshot.py
  - ci/ci_tools/storage/snapshot/git.py
context:
  architecture: ci/docs/architecture/publication.md
---
"""

import json

import pytest

from ci.ci_tools.publication.pages.policy import Publication
from ci.ci_tools.publication.pages.snapshot import apply_pages, remove_preview
from ci.ci_tools.storage.artifacts import fingerprint
from ci.ci_tools.storage.snapshot.git import update_snapshot
from ci.tests.support.local_git import git


def staged(root, request, number=1, attempt=1):
    """Create a staged site and its file manifest for the selected publication profile."""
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
    """Remove a selected PR preview without deleting other published environments."""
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


def test_older_page_attempt_cannot_replace_newer_attempt(remote, tmp_path):
    """Reject older Pages output without modifying the current published ref."""
    request = Publication("test", "report", 1)
    newer = staged(tmp_path / "new", request, number=2, attempt=2)
    first = update_snapshot(str(remote), "gh-pages", lambda root: apply_pages(root, newer, request))
    older = staged(tmp_path / "old", request, number=2, attempt=1)
    with pytest.raises(ValueError, match="newer"):
        update_snapshot(str(remote), "gh-pages", lambda root: apply_pages(root, older, request))
    assert git(remote, "rev-parse", "gh-pages") == first
