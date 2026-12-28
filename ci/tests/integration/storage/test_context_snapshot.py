"""
---
kind: tests
component: context-snapshot
purpose: Validate supported context inventories and replace previous navigation layouts.
tests:
  - ci/ci_tools/storage/snapshot/context.py
context:
  architecture: ci/docs/architecture/publication.md
---
"""

import json

import pytest

from ci.ci_tools.storage.artifacts import fingerprint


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
        (context / "module_requirements.yml").write_text("products: {}")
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
        expected.add("module_requirements.yml")
    assert {p.name for p in root.iterdir()} == expected
    assert yaml.safe_load((root / "_manifest.yml").read_text())["schema_version"] == schema
    # YAML floats compare equal to integers in Python, but are not schema versions.
    manifest_path = context / "_manifest.yml"
    original = manifest_path.read_text()
    malformed = yaml.safe_load(original)
    malformed["schema_version"] = float(schema)
    manifest_path.write_text(yaml.safe_dump(malformed))
    write_manifest(source)
    with pytest.raises(ValueError, match="Context source identity mismatch"):
        apply_context(root, source, **args)
    assert yaml.safe_load((root / "_manifest.yml").read_text())["schema_version"] == schema
    manifest_path.write_text(original)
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
