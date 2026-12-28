"""
---
kind: tests
component: context
purpose: Generate indexes from working trees and preserve valid output on failure.
tests:
  - ci/ci_tools/documentation/context.py
  - ci/ci_tools/documentation/context_sources.py
context:
  architecture: ci/docs/architecture/publication.md
  requirements: ci/docs/design/context.yml
---
"""

import subprocess
from pathlib import Path

import pytest

from ci.ci_tools.documentation.context import ContextGenerator, generate
from ci.tests.support.context_files import git, read, section, write


def test_dirty_regeneration_and_deletion(checkout):
    """context-01: Regenerate from actual modified, new and deleted files; ignore ignored files."""
    generate(checkout)
    write(checkout, "src/pkg/shape.py", '"""Modified."""\ndef revised():\n    pass\n')
    write(checkout, "src/pkg/new.py", '"""New."""\n')
    write(checkout, "ignored.py", "not Python!")
    (checkout / "docs/design.md").unlink()
    generate(checkout)
    assert read(checkout, "_manifest.yml")["source_state"] == "dirty"
    modules = section(checkout, "modules")
    assert modules["shape"][0]["symbols"] == ["revised"]
    assert modules["new"][0]["purpose"] == "New."
    assert "geometry" not in modules and "ignored" not in modules
    architecture = section(checkout, "architecture")
    assert all(item["source"] != "docs/design.md" for item in architecture)
    assert set(section(checkout, "requirements")["REQ_SHAPE"]) == {"source", "verified_by"}
    output = checkout / "build/context"
    before = {p.relative_to(output): p.read_bytes() for p in output.rglob("*") if p.is_file()}
    generate(checkout)
    assert before == {
        p.relative_to(output): p.read_bytes() for p in output.rglob("*") if p.is_file()
    }


def test_invalid_source_preserves_previous_tree(checkout):
    """context-02: Reject invalid source before replacing the previous valid output."""
    generate(checkout)
    before = (checkout / "build/context/_manifest.yml").read_bytes()
    write(checkout, "src/pkg/shape.py", "def broken(")
    with pytest.raises(SyntaxError):
        generate(checkout)
    assert (checkout / "build/context/_manifest.yml").read_bytes() == before


def test_wide_directory_keeps_one_module_index(checkout):
    """context-03: A wide source tree does not create per-module files or catalog pages."""
    for index in range(205):
        write(checkout, f"wide/module_{index:03}.py", '"""A module."""\n')
    result = generate(checkout)
    assert len(section(checkout, "modules")) == 206
    assert result["generated_files"] == 8


@pytest.mark.parametrize("manifest", [None, "[]", "[", "generator: unrelated"])
def test_unrelated_output_is_not_removed(checkout, manifest):
    """Do not overwrite output whose ownership cannot be established."""
    write(checkout, "build/context/user.txt", "keep")
    if manifest is not None:
        write(checkout, "build/context/_manifest.yml", manifest)
    with pytest.raises(ValueError, match="unrelated"):
        generate(checkout)
    assert (checkout / "build/context/user.txt").read_text() == "keep"
    if manifest is not None:
        assert (checkout / "build/context/_manifest.yml").read_text() == manifest


def test_navigation_preserves_authored_context(checkout):
    """Choose relevant source from parent catalogs and read authored API context."""
    write(checkout, "src/pkg/__init__.py", '"""Geometry package.\n\nOwns shape construction."""\n')
    write(
        checkout,
        "src/pkg/api.py",
        '"""Shape interface.\n\nNo execution here."""\n\ndef build(size: int = 1) -> int:\n    """Create a shape.\n\n    Return its size."""\n    return size\n',
    )
    write(
        checkout,
        "docs/guide.md",
        "# Guide\n\nExplains geometry boundaries.\n\n## Details\n\nFull text.\n",
    )
    generate(checkout)
    pkg = section(checkout, "modules")["init"][0]
    assert pkg["purpose"] == "Geometry package."
    api = section(checkout, "modules")["api"][0]
    assert api == {
        "source": "src/pkg/api.py",
        "purpose": "Shape interface.",
        "symbols": ["build"],
    }
    docs = section(checkout, "architecture")
    assert any(item["source"] == "docs/guide.md" and item["purpose"] == "Guide" for item in docs)


def test_context_command_without_build_tools(checkout):
    """cli-01: Generate navigation without building or testing software."""
    root = Path(__file__).resolve().parents[4]
    subprocess.run(
        ["python", "-m", "ci", "context", "--root", str(checkout)],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
    )
    assert (checkout / "build/context/_catalog.yml").is_file()
    assert not (checkout / "build/products").exists()
    assert not (checkout / "build/documentation").exists()


def test_context_generators_read_their_own_current_checkout(checkout):
    """context-01, context-02: Keep separate indexes and reread the source on each run."""
    first = ContextGenerator(checkout)
    first.run()
    second_root = checkout / "build/second"
    git(checkout, "clone", "--quiet", str(checkout), str(second_root))
    second = ContextGenerator(second_root)
    write(second_root, "src/pkg/extra.py", '"""Second checkout module."""\n')
    assert second.run()["source_files"] == 5
    assert "extra" in section(second_root, "modules")
    assert "extra" not in section(checkout, "modules")
    write(checkout, "src/pkg/new.py", '"""First checkout module."""\n')
    assert first.run()["source_files"] == 5
    assert "new" in section(checkout, "modules")
    assert "new" not in section(second_root, "modules")
    assert read(checkout, "_manifest.yml")["source_state"] == "dirty"
    assert read(second_root, "_manifest.yml")["source_state"] == "dirty"
