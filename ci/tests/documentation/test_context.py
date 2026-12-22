"""Exercise context generation on a working tree without importing its source.

---
kind: tests
component: context
purpose: "Exercise context generation on a working tree without importing its source."
context:
  architecture: ci/docs/architecture/publication.md
  requirements: ci/docs/requirements/context.yml
---
"""

import json
from pathlib import Path
import subprocess

import pytest
import yaml

from ci.ci_tools.reporting.context import generate


def git(root, *args):
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)


def write(root, path, content):
    target = root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")


def read(root, path):
    return yaml.safe_load((root / "build/context" / path).read_text(encoding="utf-8"))


@pytest.fixture
def checkout(tmp_path):
    git(tmp_path, "init")
    git(tmp_path, "config", "user.email", "test@example.invalid")
    git(tmp_path, "config", "user.name", "Context test")
    write(tmp_path, ".gitignore", "build/\nignored.py\n")
    write(tmp_path, "src/pkg/shape.py", '''"""Shape operations.

---
kind: implementation
component: geometry
purpose: Own shape construction.
context:
  requirements: docs/requirements.md
  design: docs/design.md#DES_SHAPE
---
"""

raise RuntimeError("Do not import this module")

def make_shape():
    """Create a shape. Contract: :need:''' + chr(96) + "REQ_SHAPE" + chr(96) + '''."""
    return 1
''')
    write(tmp_path, "tests/unit/test_shape.py", '''"""Shape tests."""

def test_shape(record_case):
    """Check construction."""
    record_case("CASE_SHAPE", "REQ_SHAPE")
''')
    tick = chr(96) * 3
    write(tmp_path, "docs/requirements.md", "# Requirements\n\n" + tick +
          "{req} Shape\n:id: REQ_SHAPE\n\nA shape.\n" + tick + "\n")
    write(tmp_path, "docs/design.md", "# Design\n\n" + tick +
          "{design} Shape\n:id: DES_SHAPE\n:satisfies: REQ_SHAPE\n" + tick +
          "\n\n[Requirements](requirements.md#REQ_SHAPE)\n\n::: pkg.shape\n")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-m", "fixture")
    return tmp_path


def test_explicit_and_candidate_links(checkout):
    """Preserve authored references and label convention-only candidates."""
    result = generate(checkout)
    assert result["source_files"] == 4
    document = read(checkout, "tree/docs/requirements.md.yml")
    assert document["source"] == "docs/requirements.md"
    assert "document" not in document
    assert not (checkout / "build/context/docs").exists()
    assert list((checkout / "build/context").rglob("*.md")) == [checkout / "build/context/README.md"]
    assert (checkout / "build/context/catalog.yml").read_text().startswith("directory:")
    assert not list((checkout / "build/context").rglob("*.json"))
    assert read(checkout, "manifest.yml")["source_state"] == "clean"
    source = read(checkout, "tree/src/pkg/shape.py.yml")
    assert source["summary"] == "Own shape construction."
    assert source["symbols"][0]["name"] == "make_shape"
    assert any(link["role"] == "test_candidate" and link["target"] ==
               "tests/unit/test_shape.py" for link in source["links"])
    assert any(link["role"] == "api_reference" for link in source["backlinks"])
    requirement = read(checkout, "contracts/REQ_SHAPE.yml")["references"]
    assert {item["role"] for item in requirement} == {
        "definition", "satisfies", "source_reference", "declared_test"}
    assert any(item.get("case") == "CASE_SHAPE" for item in requirement)
    assert any(link["source"] == "src/pkg/shape.py" for link in
               read(checkout, "tree/docs/requirements.md.yml")["backlinks"])
    assert any(item.get("catalog") == "tree/src/catalog.yml" for item in
               read(checkout, "catalog.yml")["entries"])


def test_dirty_regeneration_and_deletion(checkout):
    """Regenerate from actual modified, new and deleted files; ignore ignored files."""
    generate(checkout)
    write(checkout, "src/pkg/shape.py", '"""Modified."""\ndef revised():\n    pass\n')
    write(checkout, "src/pkg/new.py", '"""New."""\n')
    write(checkout, "ignored.py", "not Python!")
    (checkout / "docs/design.md").unlink()
    generate(checkout)
    assert read(checkout, "manifest.yml")["source_state"] == "dirty"
    assert read(checkout, "tree/src/pkg/shape.py.yml")["symbols"][0]["name"] == "revised"
    assert read(checkout, "tree/src/pkg/new.py.yml")["summary"] == "New."
    assert not (checkout / "build/context/tree/docs/design.md.yml").exists()
    assert not (checkout / "build/context/tree/ignored.py.yml").exists()
    assert {r["role"] for r in read(checkout, "contracts/REQ_SHAPE.yml")["references"]} == {
        "definition", "declared_test"}
    output = checkout / "build/context"
    before = {p.relative_to(output): p.read_bytes() for p in output.rglob("*") if p.is_file()}
    generate(checkout)
    assert before == {p.relative_to(output): p.read_bytes() for p in output.rglob("*") if p.is_file()}


def test_invalid_source_preserves_previous_tree(checkout):
    """Reject invalid source before replacing the previous valid output."""
    generate(checkout)
    before = (checkout / "build/context/manifest.yml").read_bytes()
    write(checkout, "src/pkg/shape.py", "def broken(")
    with pytest.raises(SyntaxError):
        generate(checkout)
    assert (checkout / "build/context/manifest.yml").read_bytes() == before


def test_wide_directory_is_paged(checkout):
    """Keep wide directory indexes scoped to at most 100 direct entries."""
    for index in range(205):
        write(checkout, f"wide/module_{index:03}.py", '"""A module."""\n')
    generate(checkout)
    catalog = read(checkout, "tree/wide/catalog.yml")
    assert len(catalog["pages"]) == 3
    sizes = [len(read(checkout, page["path"])["entries"]) for page in catalog["pages"]]
    assert sizes == [100, 100, 5]


def test_unrelated_output_is_not_removed(checkout):
    """Do not overwrite a directory that is not identified as generated context."""
    write(checkout, "build/context/user.txt", "keep")
    with pytest.raises(ValueError, match="unrelated"):
        generate(checkout)
    assert (checkout / "build/context/user.txt").read_text() == "keep"


def test_current_repository_context(tmp_path):
    """Use the public CLI against the actual repository and report measured size."""
    root = Path(__file__).resolve().parents[3]
    result = subprocess.run(["python", "-m", "ci", "context", "--root", str(root)],
                            cwd=root, check=True, capture_output=True, text=True)
    measured = json.loads(result.stdout)
    assert measured["source_files"] > 30
    manifest = read(root, "manifest.yml")
    assert manifest["source_revision"]
    assert read(root, "tree/ci/ci_tools/reporting/context.py.yml")["symbols"]
    print("CONTEXT_MEASUREMENT " + json.dumps(measured))


def test_named_target_documentation_links(tmp_path):
    """The actual named-target contracts link design, implementation and tests."""
    root = Path(__file__).resolve().parents[3]
    generate(root)
    for identity, source_symbol, case in (
        ("planning-targets-01", "load", "CASE_TARGET_INVALID_CONFIG"),
        ("planning-targets-02", "select", "CASE_TARGET_TASK_SET"),
        ("adapters-targets-01", "resolve", "CASE_TARGET_BASE_POLICY"),
    ):
        references = read(root, f"contracts/ci/{identity}.yml")["references"]
        definitions = [r for r in references if r["role"] == "definition"]
        assert len(definitions) == 1
        assert definitions[0]["source"].startswith("ci/docs/requirements/")
        assert definitions[0]["parent"] == "sys-01"
        assert any(r["role"] == "source_reference" and r["symbol"] == source_symbol
                   for r in references)
        assert any(r["role"] == "declared_test" and r["case"] == case for r in references)
    assert not (root / "docs/requirements/planning-targets.yml").exists()
    assert any(r.get("child") == "planning-targets-01"
               for r in read(root, "contracts/ci/sys-01.yml")["references"])


def test_product_requirements_remain_separate(checkout):
    """context-01: independent products can use identical requirement IDs."""
    for prefix in ("", "ci/"):
        write(checkout, prefix + "docs/requirements/system.yml",
              "requirements:\n  - id: sys-01\n    text: System behavior\n")
        write(checkout, prefix + "docs/requirements/example.yml",
              "component: example\nrequirements:\n  - id: example-01\n"
              "    text: Example behavior\n    parent: sys-01\n")
        write(checkout, prefix + "src/example.py",
              '"""Example module."""\ndef run():\n    """Implement behavior.\n\n    Implements example-01.\n    """\n')
        write(checkout, prefix + "tests/test_example.py",
              '"""Example tests."""\ndef test_run():\n    """example-01: Check behavior."""\n')
    generate(checkout)
    for prefix in ("", "ci/"):
        record = read(checkout, f"contracts/{prefix}example-01.yml")
        assert {r["source"] for r in record["references"]} == {
            prefix + "docs/requirements/example.yml",
            prefix + "src/example.py", prefix + "tests/test_example.py"}
        system = read(checkout, f"contracts/{prefix}sys-01.yml")
        assert any(r.get("child") == "example-01" for r in system["references"])
    write(checkout, "ci/docs/requirements/example.yml",
          "component: example\nrequirements:\n  - id: example-01\n"
          "    text: Example behavior\n    parent: sys-99\n")
    with pytest.raises(ValueError, match="Unknown or duplicate requirement"):
        generate(checkout)
    assert read(checkout, "contracts/ci/example-01.yml")["references"]


def test_navigation_preserves_authored_context(checkout):
    """Choose relevant source from parent catalogs and read authored API context."""
    write(checkout, "src/pkg/__init__.py", '"""Geometry package.\n\nOwns shape construction."""\n')
    write(checkout, "src/pkg/api.py", '"""Shape interface.\n\nNo execution here."""\n\ndef build(size: int = 1) -> int:\n    """Create a shape.\n\n    Return its size."""\n    return size\n')
    write(checkout, "docs/guide.md", "# Guide\n\nExplains geometry boundaries.\n\n## Details\n\nFull text.\n")
    generate(checkout)
    pkg = next(e for e in read(checkout, "tree/src/catalog.yml")["entries"] if e["name"] == "pkg/")
    assert "Owns shape construction." in pkg["summary"]
    api = read(checkout, "tree/src/pkg/api.py.yml")
    assert api["description"] == "Shape interface.\n\nNo execution here."
    assert api["symbols"][0]["signature"] == "build(size: int=1) -> int"
    assert api["symbols"][0]["description"] == "Create a shape.\n\nReturn its size."
    assert read(checkout, "tree/docs/guide.md.yml")["description"] == "Explains geometry boundaries."
    assert (checkout / "build/context/README.md").is_file()


def test_context_target_without_build_tools(tmp_path):
    """cli-01: the context target runs only the generator and records evidence."""
    root = Path(__file__).resolve().parents[3]
    output = tmp_path / "context-run"
    subprocess.run(["python", "-m", "ci", "build", "context", "--prepare",
                    "--output", str(output)], cwd=root, check=True, capture_output=True, text=True)
    evidence = json.loads((output / "run.json").read_text())
    assert evidence["plan"]["tasks"] == []
    assert evidence["timing_s"]["setup"] == 0
    assert evidence["metadata"]["publication_policy"] == "none"
    assert (output / "context/catalog.yml").is_file()
    assert not (output / "context/docs").exists()
    assert not (output / "documentation").exists()
    assert not (output / "products").exists()


def write_use_cases(root, prefix=""):
    """Provide one numbered group containing a linked and an unlinked case."""
    write(root, prefix + "docs/use-cases/uc01-example.yml",
          "group: Example\ndescription: Test behavior.\nuse_cases:\n"
          "  - id: uc01-01\n    title: Run example\n    actor: Developer\n"
          "    steps: [Request operation, Receive result]\n"
          "  - id: uc01-02\n    title: Run another example\n    actor: Developer\n"
          "    steps: [Request other operation, Receive result]\n")


def test_use_case_parent_and_test_links(checkout):
    """context-02: Derive links from single and multiple parents and test docstrings."""
    for prefix in ("", "ci/"):
        write_use_cases(checkout, prefix)
        write(checkout, prefix + "docs/requirements/system.yml",
              "requirements:\n  - id: sys-01\n    text: First behavior\n"
              "    parent: uc01-01\n  - id: sys-02\n    text: Shared behavior\n"
              "    parent: [uc01-01, uc01-02]\n")
        write(checkout, prefix + "tests/integration/test_example.py",
              '"""Integration tests."""\ndef test_run():\n    """uc01-01: Check the actor result."""\n')
    generate(checkout)
    for prefix in ("", "ci/"):
        group = read(checkout, f"tree/{prefix}docs/use-cases/uc01-example.yml.yml")
        first, second = group["use_cases"]
        assert first["system_requirements"] == ["sys-01", "sys-02"]
        assert first["declared_tests"] == [
            {"source": prefix + "tests/integration/test_example.py", "line": 2}]
        assert second["system_requirements"] == ["sys-02"]
        assert second["declared_tests"] == []
        assert first["record"] == f"contracts/{prefix}uc01-01.yml"
        refs = read(checkout, first["record"])["references"]
        assert all(r["source"].startswith("ci/") == bool(prefix) for r in refs)
        assert any(r["role"] == "definition" and r["kind"] == "use_case" for r in refs)
        assert any(r["role"] == "parent" and r["child"] == "sys-02" for r in refs)
    write(checkout, "ci/docs/requirements/system.yml",
          "requirements:\n  - id: sys-01\n    text: Unlinked\n")
    generate(checkout)
    assert read(checkout, "tree/ci/docs/use-cases/uc01-example.yml.yml")["use_cases"][1]["system_requirements"] == []


@pytest.mark.parametrize("parent", ["uc99-01", "sys-02", "[]", "[uc01-01, uc01-01]", "null"])
def test_invalid_use_case_parent_preserves_context(checkout, parent):
    """context-02: Invalid system parents fail before replacing existing output."""
    write_use_cases(checkout)
    generate(checkout)
    before = (checkout / "build/context/manifest.yml").read_bytes()
    write(checkout, "docs/requirements/system.yml",
          f"requirements:\n  - id: sys-01\n    text: Behavior\n    parent: {parent}\n")
    with pytest.raises(ValueError):
        generate(checkout)
    assert (checkout / "build/context/manifest.yml").read_bytes() == before


@pytest.mark.parametrize("old,new", [
    ("uc01-02", "uc01-01"),
    ("uc01-02", "uc02-02"),
    ("steps: [Request operation, Receive result]", "steps: []"),
    ("actor: Developer", "unknown: Developer"),
    ("actor: Developer", "actor: Developer\n    status: unsupported"),
    ("group: Example", "group: Example\ngroup: Duplicate"),
])
def test_invalid_use_case_group(checkout, old, new):
    """context-02: Reject malformed case definitions and mismatched or duplicate IDs."""
    write_use_cases(checkout)
    path = checkout / "docs/use-cases/uc01-example.yml"
    path.write_text(path.read_text().replace(old, new, 1))
    with pytest.raises(ValueError, match=""):
        generate(checkout)


def test_duplicate_group_number(checkout):
    """context-02: A group number identifies only one source file per product."""
    write_use_cases(checkout)
    path = checkout / "docs/use-cases/uc01-example.yml"
    write(checkout, "docs/use-cases/uc01-other.yml", path.read_text())
    with pytest.raises(ValueError, match="Duplicate use-case group"):
        generate(checkout)


def test_current_use_case_navigation(checkout):
    """context-02: The repository's own cases link to system requirements."""
    root = Path(__file__).resolve().parents[3]
    generate(root)
    group = read(root, "tree/ci/docs/use-cases/uc01-standalone-development.yml.yml")
    assert [case["id"] for case in group["use_cases"]] == [
        "uc01-01", "uc01-02", "uc01-03", "uc01-04"]
    assert group["use_cases"][1]["system_requirements"] == ["sys-05"]
    manual = read(root, "tree/ci/docs/use-cases/uc03-manual-flows.yml.yml")["use_cases"]
    assert [case["id"] for case in manual] == ["uc03-01", "uc03-02", "uc03-03", "uc03-04"]
    assert manual[1]["system_requirements"] == ["sys-16", "sys-17"]
