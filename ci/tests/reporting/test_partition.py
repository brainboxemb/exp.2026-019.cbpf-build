"""
---
kind: tests
component: partition
purpose: "Partition every file exactly once, including failed invocation evidence."
context:
  architecture: ci/docs/architecture/publication.md
---
"""

# Partition real temporary output files into independent artifact groups.
# Compare file contents and paths; retain early-failure diagnostics and reject symlinks.

import pytest

from ci.ci_tools.storage.partition import partition


def test_partition_disjoint_and_canonical(tmp_path):
    """Partition retained files into disjoint artifact groups without changing paths or bytes.

    Scenario:
    - Create run/report JSON, wheels, HTML/assets, context YAML and diagnostic files in a temporary
      source tree. Put each filename in its file content.
    - Partition into report, products, documentation, context and diagnostics.
    - Expect each group to contain exactly its listed paths and identical bytes. Total destination
      files must equal the original file count.
    """
    source, output = tmp_path / "source", tmp_path / "output"
    groups = {
        "report": ["run.json", "job.json", "manifest.json", "reports/summary.md"],
        "products": ["products/ci/a.whl", "products/library/b.whl"],
        "documentation": ["documentation/index.html", "documentation/assets/app.js"],
        "context": ["context/manifest.yml", "context/catalog.yml", "context/docs/README.md"],
        "diagnostics": [
            "logs/build.log",
            "tests/ci-unit.xml",
            "timing/setup.json",
            "benchmark/run.json",
            "staged/stage.json",
            "configuration-error.txt",
        ],
    }
    for names in groups.values():
        for name in names:
            path = source / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(name)
    partition(source, output)
    for group, names in groups.items():
        assert sorted(
            p.relative_to(output / group).as_posix()
            for p in (output / group).rglob("*")
            if p.is_file()
        ) == sorted(names)
        for name in names:
            assert (output / group / name).read_bytes() == (source / name).read_bytes()
    assert len(list(p for p in output.rglob("*") if p.is_file())) == sum(map(len, groups.values()))


def test_partition_early_failure(tmp_path):
    """Retain early failure diagnostics without inventing product output.

    Scenario:
    - Create only configuration-error.txt with an invalid-configuration diagnostic.
    - Partition the incomplete output.
    - Expect that file under diagnostics and no products directory.
    """
    source = tmp_path / "source"
    source.mkdir()
    (source / "configuration-error.txt").write_text("invalid configuration")
    output = tmp_path / "output"
    partition(source, output)
    assert (output / "diagnostics/configuration-error.txt").is_file()
    assert not (output / "products").exists()


def test_partition_rejects_symlink(tmp_path):
    """Reject symbolic links when partitioning retained output.

    Scenario:
    - Create a source directory containing a symbolic link to an external path.
    - Call partition on that directory.
    - Expect ValueError mentioning the symlink.
    """
    source = tmp_path / "source"
    source.mkdir()
    (source / "link").symlink_to(tmp_path / "external")
    with pytest.raises(ValueError, match="symlink"):
        partition(source, tmp_path / "output")
