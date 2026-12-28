"""
---
kind: tests
component: manifest
purpose: "Verify the publication inventory against actual files and canonical paths."
tests:
  - ci/ci_tools/storage/manifest.py
  - ci/ci_tools/storage/artifacts.py
  - ci/ci_tools/reporting/layout.py
context:
  architecture: ci/docs/architecture/publication.md
---
"""

# Create a small build output directory with known files and producer metadata.
# Check the generated inventory and file hashes, including refusal of symlinks.

import json

import pytest

from ci.ci_tools.reporting.layout import evidence_root
from ci.ci_tools.storage.artifacts import fingerprint
from ci.ci_tools.storage.manifest import write_manifest


def create_run(root):
    root.mkdir()
    (root / "run.json").write_text(
        json.dumps(
            {
                "metadata": {"revision": "rev", "run_id": "42", "run_attempt": "1"},
                "request": {"scope": "docs"},
                "plan": {"tasks": ["docs-build"]},
                "passed": True,
                "timing_s": {},
                "results": [{"task": "docs-build", "status": "passed", "duration_s": 0.1}],
            }
        )
    )
    (root / "documentation").mkdir()
    (root / "documentation/index.html").write_text("<html>site</html>")


def test_manifest_inventory_and_report(tmp_path):
    """Record original producer identity and hashes of the available retained files."""
    root = tmp_path / "run"
    create_run(root)
    (root / "staged").mkdir()
    (root / "staged/duplicate").write_text("not primary output")
    manifest = write_manifest(root)
    manifest = json.loads((root / "manifest.json").read_text())
    assert manifest["producer"]["revision"] == "rev"
    assert manifest["passed"] is True
    assert set(manifest["files"]) == {"run.json", "documentation/index.html"}
    assert manifest["files"]["documentation/index.html"] == fingerprint(
        root / "documentation/index.html"
    )


def test_manifest_rejects_symlink(tmp_path):
    """Reject symbolic links when creating the retained file inventory."""
    root = tmp_path / "run"
    create_run(root)
    try:
        (root / "documentation/link").symlink_to(root / "run.json")
    except OSError:
        pytest.skip("Symlink creation unavailable")
    with pytest.raises(ValueError, match="symlink"):
        write_manifest(root)


def test_legacy_evidence_root(tmp_path):
    """Resolve the evidence directory of a legacy build."""
    root = tmp_path / "old"
    root.mkdir()
    create_run(root / "run")
    assert evidence_root(root, "build") == root / "run"
