"""
---
kind: tests
component: context
purpose: >-
  Verify navigation generation from Git working trees without importing documented source. Cover
  product grouping, traceability, compact records and rejection of invalid input before
  replacing prior output.
tests:
  - ci/ci_tools/documentation/context.py
context:
  architecture: ci/docs/architecture/publication.md
  requirements: ci/docs/requirements/context.yml
---
"""

import json
import subprocess
from pathlib import Path

import pytest
import yaml

from ci.ci_tools.documentation.context import generate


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
    write(
        tmp_path,
        "src/pkg/shape.py",
        '''"""Shape operations.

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
    """Create a shape. Contract: :need:'''
        + chr(96)
        + "REQ_SHAPE"
        + chr(96)
        + '''."""
    return 1
''',
    )
    write(
        tmp_path,
        "tests/unit/test_shape.py",
        '''"""Shape tests."""

def test_shape(record_case):
    """Check construction."""
    record_case("CASE_SHAPE", "REQ_SHAPE")
''',
    )
    tick = chr(96) * 3
    write(
        tmp_path,
        "docs/requirements.md",
        "# Requirements\n\n" + tick + "{req} Shape\n:id: REQ_SHAPE\n\nA shape.\n" + tick + "\n",
    )
    write(
        tmp_path,
        "docs/design.md",
        "# Design\n\n"
        + tick
        + "{design} Shape\n:id: DES_SHAPE\n:satisfies: REQ_SHAPE\n"
        + tick
        + "\n\n[Requirements](requirements.md#REQ_SHAPE)\n\n::: pkg.shape\n",
    )
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-m", "fixture")
    return tmp_path


def test_explicit_and_candidate_links(checkout):
    """Preserve authored references and label convention-only candidates."""
    result = generate(checkout)
    assert result["source_files"] == 4
    architecture = read(checkout, "consumer/architecture/_catalog.yml")["entries"]
    document = next(item for item in architecture if item["source"] == "docs/requirements.md")
    assert "document" not in document
    assert not (checkout / "build/context/tree").exists()
    assert not (checkout / "build/context/contracts").exists()
    assert not list((checkout / "build/context").rglob("*.md"))
    assert read(checkout, "_catalog.yml")["products"] == [
        {"name": "consumer", "record": "consumer/_catalog.yml"}
    ]
    assert not list((checkout / "build/context").rglob("*.json"))
    assert read(checkout, "_manifest.yml")["source_state"] == "clean"
    source = read(checkout, "consumer/modules/geometry.yml")["files"][0]
    assert source["purpose"] == "Own shape construction."
    assert source["interfaces"] == ["make_shape()"]
    assert source["implements"] == ["REQ_SHAPE"]
    assert "docs/design.md" in source["documents"]
    assert "docs/requirements.md" in source["documents"]
    requirement = read(checkout, "consumer/requirements/REQ_SHAPE.yml")["references"]
    assert {item["role"] for item in requirement} == {
        "definition",
        "satisfies",
        "source_reference",
        "declared_test",
    }
    assert any(item.get("case") == "CASE_SHAPE" for item in requirement)
    assert any(link["source"] == "src/pkg/shape.py" for link in document["referenced_by"])
    assert source["requirement_tests"] == ["tests/unit/test_shape.py"]
    assert "candidate_tests" not in source
    assert set(source) == {
        "source",
        "purpose",
        "interfaces",
        "implements",
        "documents",
        "requirement_tests",
    }
    assert (
        read(checkout, "consumer/_catalog.yml")["sections"]["modules"]["record"]
        == "consumer/modules/_catalog.yml"
    )


def test_dirty_regeneration_and_deletion(checkout):
    """Regenerate from actual modified, new and deleted files; ignore ignored files."""
    generate(checkout)
    write(checkout, "src/pkg/shape.py", '"""Modified."""\ndef revised():\n    pass\n')
    write(checkout, "src/pkg/new.py", '"""New."""\n')
    write(checkout, "ignored.py", "not Python!")
    (checkout / "docs/design.md").unlink()
    generate(checkout)
    assert read(checkout, "_manifest.yml")["source_state"] == "dirty"
    assert read(checkout, "consumer/modules/shape.yml")["files"][0]["interfaces"] == ["revised()"]
    assert read(checkout, "consumer/modules/new.yml")["files"][0]["purpose"] == "New."
    assert not (checkout / "build/context/consumer/modules/geometry.yml").exists()
    assert not (checkout / "build/context/consumer/modules/ignored.yml").exists()
    architecture = read(checkout, "consumer/architecture/_catalog.yml")["entries"]
    assert all(item["source"] != "docs/design.md" for item in architecture)
    assert {
        r["role"] for r in read(checkout, "consumer/requirements/REQ_SHAPE.yml")["references"]
    } == {"definition", "declared_test"}
    output = checkout / "build/context"
    before = {p.relative_to(output): p.read_bytes() for p in output.rglob("*") if p.is_file()}
    generate(checkout)
    assert before == {
        p.relative_to(output): p.read_bytes() for p in output.rglob("*") if p.is_file()
    }


def test_invalid_source_preserves_previous_tree(checkout):
    """Reject invalid source before replacing the previous valid output."""
    generate(checkout)
    before = (checkout / "build/context/_manifest.yml").read_bytes()
    write(checkout, "src/pkg/shape.py", "def broken(")
    with pytest.raises(SyntaxError):
        generate(checkout)
    assert (checkout / "build/context/_manifest.yml").read_bytes() == before


def test_wide_directory_is_paged(checkout):
    """Keep wide functional catalogs scoped to at most 100 entries."""
    for index in range(205):
        write(checkout, f"wide/module_{index:03}.py", '"""A module."""\n')
    generate(checkout)
    catalog = read(checkout, "consumer/modules/_catalog.yml")
    assert len(catalog["pages"]) == 3
    sizes = [len(read(checkout, page["path"])["entries"]) for page in catalog["pages"]]
    assert sizes == [100, 100, 6]


def test_unrelated_output_is_not_removed(checkout):
    """Do not overwrite a directory that is not identified as generated context."""
    write(checkout, "build/context/user.txt", "keep")
    with pytest.raises(ValueError, match="unrelated"):
        generate(checkout)
    assert (checkout / "build/context/user.txt").read_text() == "keep"


def test_current_repository_context(tmp_path):
    """Use the public CLI against the actual repository and report measured size."""
    root = Path(__file__).resolve().parents[3]
    result = subprocess.run(
        ["python", "-m", "ci", "context", "--root", str(root)],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
    )
    measured = json.loads(result.stdout)
    assert measured["source_files"] > 30
    manifest = read(root, "_manifest.yml")
    assert manifest["source_revision"]
    assert any(
        item["source"] == "ci/ci_tools/documentation/context.py" and item["interfaces"]
        for item in read(root, "ci/modules/context.yml")["files"]
    )
    print("CONTEXT_MEASUREMENT " + json.dumps(measured))


def test_job_documentation_links():
    """The job request contract links its requirement, implementation and tests."""
    root = Path(__file__).resolve().parents[3]
    generate(root)
    references = read(root, "ci/requirements/job-01.yml")["references"]
    assert any(r["role"] == "definition" and r["parent"] == "sys-14" for r in references)
    assert any(r["role"] == "source_reference" and r["symbol"] == "load_job" for r in references)
    assert any(r["role"] == "declared_test" for r in references)
    assert any(
        r.get("child") == "job-01" for r in read(root, "ci/requirements/sys-14.yml")["references"]
    )


def test_product_requirements_remain_separate(checkout):
    """context-01: independent products can use identical requirement IDs."""
    for prefix in ("", "ci/"):
        write(
            checkout,
            prefix + "docs/requirements/system.yml",
            "requirements:\n  - id: sys-01\n    text: System behavior\n",
        )
        write(
            checkout,
            prefix + "docs/requirements/example.yml",
            "component: example\nrequirements:\n  - id: example-01\n"
            "    text: Example behavior\n    parent: sys-01\n",
        )
        write(
            checkout,
            prefix + "src/example.py",
            '"""Example module."""\ndef run():\n    """Implement behavior.\n\n    Implements example-01.\n    """\n',
        )
        write(
            checkout,
            prefix + "tests/test_example.py",
            '"""Example tests."""\ndef test_run():\n    """example-01: Check behavior."""\n',
        )
    generate(checkout)
    for prefix in ("", "ci/"):
        product = "ci" if prefix else "consumer"
        record = read(checkout, f"{product}/requirements/example-01.yml")
        assert {r["source"] for r in record["references"]} == {
            prefix + "docs/requirements/example.yml",
            prefix + "src/example.py",
            prefix + "tests/test_example.py",
        }
        system = read(checkout, f"{product}/requirements/sys-01.yml")
        assert any(r.get("child") == "example-01" for r in system["references"])
    write(
        checkout,
        "ci/docs/requirements/example.yml",
        "component: example\nrequirements:\n  - id: example-01\n"
        "    text: Example behavior\n    parent: sys-99\n",
    )
    with pytest.raises(ValueError, match="Unknown or duplicate requirement"):
        generate(checkout)
    assert read(checkout, "ci/requirements/example-01.yml")["references"]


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
    pkg = read(checkout, "consumer/modules/init.yml")["files"][0]
    assert pkg["purpose"] == "Geometry package."
    api = read(checkout, "consumer/modules/api.yml")["files"][0]
    assert api == {
        "source": "src/pkg/api.py",
        "purpose": "Shape interface.",
        "interfaces": ["build(size: int=1) -> int"],
    }
    docs = read(checkout, "consumer/architecture/_catalog.yml")["entries"]
    assert any(
        item["source"] == "docs/guide.md" and item["summary"] == "Explains geometry boundaries."
        for item in docs
    )


def test_context_command_without_build_tools(checkout):
    """cli-01: Generate navigation without building or testing software."""
    root = Path(__file__).resolve().parents[3]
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


def write_use_cases(root, prefix=""):
    """Provide one numbered group containing a linked and an unlinked case."""
    write(
        root,
        prefix + "docs/use-cases/uc01-example.yml",
        "group: Example\ndescription: Test behavior.\nuse_cases:\n"
        "  - id: uc01-01\n    title: Run example\n    actor: Developer\n"
        "    goal: Receive the operation result.\n"
        "  - id: uc01-02\n    title: Run another example\n    actor: Developer\n"
        "    goal: Receive another operation result.\n",
    )


def test_use_case_parent_and_test_links(checkout):
    """context-02: Derive links from single and multiple parents and test docstrings."""
    for prefix in ("", "ci/"):
        write_use_cases(checkout, prefix)
        write(
            checkout,
            prefix + "docs/requirements/system.yml",
            "requirements:\n  - id: sys-01\n    text: First behavior\n"
            "    parent: uc01-01\n  - id: sys-02\n    text: Shared behavior\n"
            "    parent: [uc01-01, uc01-02]\n",
        )
        write(
            checkout,
            prefix + "tests/integration/test_example.py",
            '"""Integration tests."""\ndef test_run():\n    """uc01-01: Check the actor result."""\n',
        )
    generate(checkout)
    for prefix in ("", "ci/"):
        product = "ci" if prefix else "consumer"
        group = read(checkout, f"{product}/use-cases/uc01-example.yml")
        first, second = group["use_cases"]
        assert first["system_requirements"] == ["sys-01", "sys-02"]
        assert first["declared_tests"] == [
            {"source": prefix + "tests/integration/test_example.py", "line": 2}
        ]
        assert second["system_requirements"] == ["sys-02"]
        assert second["declared_tests"] == []
        refs = first["references"]
        assert all(r["source"].startswith("ci/") == bool(prefix) for r in refs)
        assert any(r["role"] == "definition" and r["kind"] == "use_case" for r in refs)
        assert any(r["role"] == "parent" and r["child"] == "sys-02" for r in refs)
    write(
        checkout,
        "ci/docs/requirements/system.yml",
        "requirements:\n  - id: sys-01\n    text: Unlinked\n",
    )
    generate(checkout)
    assert (
        read(checkout, "ci/use-cases/uc01-example.yml")["use_cases"][1]["system_requirements"] == []
    )


@pytest.mark.parametrize("parent", ["uc99-01", "sys-02", "[]", "[uc01-01, uc01-01]", "null"])
def test_invalid_use_case_parent_preserves_context(checkout, parent):
    """context-02: Invalid system parents fail before replacing existing output."""
    write_use_cases(checkout)
    generate(checkout)
    before = (checkout / "build/context/_manifest.yml").read_bytes()
    write(
        checkout,
        "docs/requirements/system.yml",
        f"requirements:\n  - id: sys-01\n    text: Behavior\n    parent: {parent}\n",
    )
    with pytest.raises(ValueError):
        generate(checkout)
    assert (checkout / "build/context/_manifest.yml").read_bytes() == before


@pytest.mark.parametrize(
    "old,new",
    [
        ("uc01-02", "uc01-01"),
        ("uc01-02", "uc02-02"),
        ("goal: Receive the operation result.", "goal: ''"),
        ("goal: Receive the operation result.", "steps: []"),
        ("goal: Receive the operation result.", "goal: Example\n    steps: [Run]"),
        ("actor: Developer", "unknown: Developer"),
        ("actor: Developer", "actor: Developer\n    status: unsupported"),
        ("group: Example", "group: Example\ngroup: Duplicate"),
    ],
)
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
    group = read(root, "ci/use-cases/uc01-standalone-development.yml")
    assert [case["id"] for case in group["use_cases"]] == [
        "uc01-01",
        "uc01-02",
    ]
    assert group["use_cases"][1]["system_requirements"] == ["sys-05", "sys-06", "sys-12"]
    github = read(root, "ci/use-cases/uc02-github-context.yml")["use_cases"]
    assert [case["id"] for case in github] == ["uc02-01", "uc02-02", "uc02-04"]
    assert github[-1]["system_requirements"] == ["sys-02", "sys-08", "sys-09", "sys-21"]
    manual = read(root, "ci/use-cases/uc03-manual-flows.yml")["use_cases"]
    assert [case["id"] for case in manual] == [
        "uc03-01",
        "uc03-02",
        "uc03-04",
        "uc03-05",
        "uc03-06",
    ]
    assert manual[1]["system_requirements"] == ["sys-16", "sys-17"]
    assert manual[3]["system_requirements"] == ["sys-19", "sys-20"]
    assert manual[4]["system_requirements"] == ["sys-01", "sys-16"]


def test_functional_component_index(checkout):
    """context-03: Group related source and test modules and omit change history."""
    write(
        checkout,
        "src/pkg/other.py",
        '''"""Another geometry operation.

---
kind: implementation
component: geometry
purpose: Own another operation.
---
"""
''',
    )
    write(checkout, "docs/changes/CR-001-old.md", "# Old change\nHistorical details.\n")
    generate(checkout)
    index = checkout / "build/context"
    record = read(checkout, "consumer/modules/geometry.yml")
    assert {item["source"] for item in record["files"]} == {"src/pkg/shape.py", "src/pkg/other.py"}
    assert read(checkout, "_manifest.yml")["schema_version"] == 3
    assert not any("CR-001-old" in p.read_text(encoding="utf-8") for p in index.rglob("*.yml"))
    assert not (index / "tree").exists()
    assert not (index / "contracts").exists()


def test_compact_module_candidate_and_legacy_replacement(checkout):
    """context-04: Keep filename-only candidates distinct and replace old generated names."""
    write(checkout, "src/pkg/shape.py", '"""Shape module."""\ndef make_shape():\n    pass\n')
    write(checkout, "build/context/manifest.yml", "generator: ci-context\nschema_version: 2\n")
    write(checkout, "build/context/catalog.yml", "products: []\n")
    generate(checkout)
    index = checkout / "build/context"
    assert not (index / "manifest.yml").exists()
    assert not list(index.rglob("catalog.yml"))
    source = read(checkout, "consumer/modules/shape.yml")["files"][0]
    assert source["candidate_tests"] == ["tests/unit/test_shape.py"]
    assert "tested_by" not in source and "requirement_tests" not in source
    assert read(checkout, "_manifest.yml")["entry"] == "_catalog.yml"


def test_direct_software_test_without_requirements(checkout):
    """context-05: Trace unit tests directly to multiple software files without requirements."""
    write(checkout, "src/pkg/shape.py", '"""Shape module."""\ndef make_shape():\n    pass\n')
    write(checkout, "src/pkg/other.py", '"""Other module."""\n')
    write(
        checkout,
        "tests/unit/test_shape.py",
        '''"""Shape and other tests.

---
kind: tests
component: shape
purpose: Verify software items.
tests:
  - src/pkg/shape.py::make_shape
  - src/pkg/other.py
---
"""

def test_shape():
    assert True
''',
    )
    generate(checkout)
    for name in ("shape", "other"):
        record = read(checkout, f"consumer/modules/{name}.yml")["files"][0]
        assert record["tested_by"] == ["tests/unit/test_shape.py"]
        assert "implements" not in record and "candidate_tests" not in record
    test = read(checkout, "consumer/tests/shape.yml")["files"][0]
    assert [
        (link["target"], link["anchor"]) for link in test["links"] if link["role"] == "tests"
    ] == [("src/pkg/shape.py", "make_shape"), ("src/pkg/other.py", "")]


def test_invalid_software_test_preserves_index(checkout):
    """context-05: A nonexistent software subject cannot publish misleading traceability."""
    generate(checkout)
    before = (checkout / "build/context/_manifest.yml").read_bytes()
    write(
        checkout,
        "tests/unit/test_shape.py",
        '''"""Tests.

---
kind: tests
component: shape
purpose: Verify software.
tests: src/pkg/missing.py
---
"""
''',
    )
    with pytest.raises(ValueError, match="Invalid tests target"):
        generate(checkout)
    assert (checkout / "build/context/_manifest.yml").read_bytes() == before


def test_run_record_direct_traceability():
    """context-05: Actual run-record and run-history tests have explicit software subjects."""
    root = Path(__file__).resolve().parents[3]
    generate(root)
    for component in ("run-record", "run-history"):
        record = read(root, f"ci/modules/{component}.yml")["files"][0]
        assert "ci/tests/publication/test_run_record.py" in record["tested_by"]


def test_typed_contracts_and_dependencies(checkout):
    """context-05: Typed contracts and dependencies resolve to their declared targets."""
    write(
        checkout,
        "docs/requirements/system.yml",
        "requirements:\n  - id: sys-01\n    text: Shape behavior\n",
    )
    write(
        checkout,
        "src/pkg/shape.py",
        '''"""Shape.

---
kind: implementation
component: shape
purpose: Shape behavior.
implements: [sys-01]
depends_on: [src/pkg/other.py]
---
"""
''',
    )
    write(checkout, "src/pkg/other.py", '"""Other."""\n')
    write(
        checkout,
        "tests/unit/test_shape.py",
        '''"""Shape tests.

---
kind: tests
component: shape
purpose: Verify shape.
verifies: [sys-01]
tests: [src/pkg/shape.py]
---
"""
''',
    )
    generate(checkout)
    shape = read(checkout, "consumer/modules/shape.yml")["files"][0]
    other = read(checkout, "consumer/modules/other.yml")["files"][0]
    assert shape["implements"] == ["sys-01"]
    assert shape["depends_on"] == ["src/pkg/other.py"]
    assert other["used_by"] == ["src/pkg/shape.py"]
    assert shape["tested_by"] == ["tests/unit/test_shape.py"]
    refs = read(checkout, "consumer/requirements/sys-01.yml")["references"]
    assert {r["role"] for r in refs} == {"definition", "source_reference", "declared_test"}


def test_source_sections_use_exact_product_paths(checkout):
    """context-03: Index supported source paths and exclude unrelated YAML."""
    write(
        checkout,
        "ci/docs/requirements/system.yml",
        "requirements:\n  - id: sys-01\n    text: CI behavior\n",
    )
    write(checkout, "docs/api.yml", "api: []\n")
    write(checkout, "ci/docs/api.yml", "api: []\n")
    write(checkout, "ci/docs/requirements/nested/system.yml", "not a requirement file")
    write(checkout, "other/docs/requirements/system.yml", "not a requirement file")
    write(checkout, "ci/features/steps/shape.py", '"""Feature steps."""\n')
    generate(checkout)
    assert read(checkout, "ci/requirements/sys-01.yml")["id"] == "sys-01"
    assert (
        read(checkout, "ci/tests/shape.yml")["files"][0]["source"] == "ci/features/steps/shape.py"
    )
    assert any(
        item["source"] == "ci/docs/api.yml"
        for item in read(checkout, "ci/architecture/_catalog.yml")["entries"]
    )
    assert any(
        item["source"] == "docs/api.yml"
        for item in read(checkout, "consumer/architecture/_catalog.yml")["entries"]
    )
    assert read(checkout, "_manifest.yml")["source_files"] == 8


def test_invalid_header_preserves_previous_index(checkout):
    """context-06: Reject unknown metadata before replacing a valid index."""
    generate(checkout)
    before = (checkout / "build/context/_manifest.yml").read_bytes()
    write(
        checkout,
        "src/pkg/shape.py",
        '"""\n---\nkind: implementation\ncomponent: geometry\n'
        'purpose: Own shape construction.\nunknown: true\n---\n"""\n',
    )
    with pytest.raises(ValueError, match="Unknown documentation header field"):
        generate(checkout)
    assert (checkout / "build/context/_manifest.yml").read_bytes() == before


def test_system_requirement_groups_keep_id_links(checkout):
    """context-02: Group navigation without changing individual contract identities."""
    write_use_cases(checkout)
    first = (
        "group: Execution\ndescription: Run work.\nrequirements:\n"
        "  - id: sys-14\n    text: Execute a job\n    parent: uc01-01\n"
    )
    second = (
        "group: Reporting\ndescription: Report work.\nrequirements:\n"
        "  - id: sys-02\n    text: Report the result\n    parent: uc01-01\n"
    )
    write(checkout, "docs/requirements/system/sys01-execution.yml", first)
    write(checkout, "docs/requirements/system/sys02-reporting.yml", second)
    write(
        checkout,
        "docs/requirements/example.yml",
        "component: example\nrequirements:\n  - id: example-01\n"
        "    text: Execute\n    parent: sys-14\n",
    )
    generate(checkout)
    group = read(checkout, "consumer/requirements/sys01-execution.yml")
    assert group["summary"] == "Execution"
    assert group["requirements"] == [{"id": "sys-14", "record": "consumer/requirements/sys-14.yml"}]
    catalog = read(checkout, "consumer/requirements/_catalog.yml")["entries"]
    assert {row["name"] for row in catalog} == {
        "sys01-execution",
        "sys02-reporting",
        "example-01",
        "DES_SHAPE",
        "REQ_SHAPE",
    }
    refs = read(checkout, "consumer/requirements/sys-14.yml")["references"]
    assert any(r.get("child") == "example-01" for r in refs)
    cases = read(checkout, "consumer/use-cases/uc01-example.yml")["use_cases"]
    assert cases[0]["system_requirements"] == ["sys-02", "sys-14"]
    before = (checkout / "build/context/_manifest.yml").read_bytes()
    write(checkout, "docs/requirements/system/sys03-other.yml", first)
    with pytest.raises(ValueError, match="duplicate requirement"):
        generate(checkout)
    assert (checkout / "build/context/_manifest.yml").read_bytes() == before


def test_duplicate_system_group_number(checkout):
    """context-02: A numbered system requirement group identifies one source file."""
    for name, identity in (("execution", "sys-01"), ("other", "sys-02")):
        write(
            checkout,
            f"docs/requirements/system/sys01-{name}.yml",
            f"group: Example\ndescription: Behavior.\nrequirements:\n"
            f"  - id: {identity}\n    text: Behavior\n",
        )
    with pytest.raises(ValueError, match="Duplicate system requirement group"):
        generate(checkout)
