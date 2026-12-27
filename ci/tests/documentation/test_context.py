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
  - ci/ci_tools/documentation/context_sources.py
context:
  architecture: ci/docs/architecture/publication.md
  requirements: ci/docs/design/context.yml
---
"""

import json
import subprocess
from pathlib import Path

import pytest
import yaml

from ci.ci_tools.documentation.context import ContextGenerator, generate


def git(root, *args):
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)


def write(root, path, content):
    target = root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")


def read(root, path):
    return yaml.safe_load((root / "build/context" / path).read_text(encoding="utf-8"))


def section(root, name, product="root"):
    return read(root, name + ".yml")["products"][product]


def define_products(root):
    write(root, "pyproject.toml", '[project]\nname = "demo"\n')
    write(root, "ci/pyproject.toml", '[project]\nname = "tools"\n')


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
    """context-04: Preserve authored references and label convention-only candidates."""
    result = generate(checkout)
    assert result["source_files"] == 4
    assert result["generated_files"] == 8
    architecture = section(checkout, "architecture")
    document = next(item for item in architecture if item["source"] == "docs/requirements.md")
    assert set(document) == {"source", "purpose"}
    assert read(checkout, "_catalog.yml")["products"] == [{"name": "root", "root": "."}]
    assert read(checkout, "_catalog.yml")["sections"]["modules"] == "modules.yml"
    assert read(checkout, "_manifest.yml")["source_state"] == "clean"
    source = section(checkout, "modules")["geometry"][0]
    assert source["purpose"] == "Own shape construction."
    assert source["symbols"] == ["make_shape"]
    assert source["implements"] == ["REQ_SHAPE"]
    assert "docs/design.md" in source["documents"]
    assert "docs/requirements.md" in source["documents"]
    requirement = section(checkout, "requirements")["REQ_SHAPE"]
    assert requirement["source"] == "docs/requirements.md"
    assert requirement["satisfied_by"] == ["docs/design.md#DES_SHAPE"]
    assert requirement["implemented_by"] == ["src/pkg/shape.py::make_shape"]
    assert any(item.get("case") == "CASE_SHAPE" for item in requirement["verified_by"])
    assert source["requirement_tests"] == ["tests/unit/test_shape.py"]
    assert "candidate_tests" not in source
    assert set(source) == {
        "source",
        "purpose",
        "symbols",
        "implements",
        "documents",
        "requirement_tests",
    }
    assert set(section(checkout, "tests")["shape"][0]) == {"source", "purpose", "verifies", "cases"}
    assert set(requirement) == {"source", "implemented_by", "verified_by", "satisfied_by"}
    assert sorted(p.name for p in (checkout / "build/context").iterdir()) == [
        "_catalog.yml",
        "_manifest.yml",
        "architecture.yml",
        "module_requirements.yml",
        "modules.yml",
        "requirements.yml",
        "tests.yml",
        "use-cases.yml",
    ]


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


@pytest.fixture(scope="module")
def repository_context():
    """Generate the real checkout index once for the read-only navigation checks."""
    root = Path(__file__).resolve().parents[3]
    result = subprocess.run(
        ["python", "-m", "ci", "context", "--root", str(root)],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
    )
    return root, json.loads(result.stdout)


def test_current_repository_context(repository_context):
    """Use the public CLI against the actual repository and report measured size."""
    root, measured = repository_context
    assert measured["source_files"] > 30
    manifest = read(root, "_manifest.yml")
    assert manifest["source_revision"]
    assert any(
        item["source"] == "ci/ci_tools/documentation/context.py" and item["symbols"]
        for item in section(root, "modules", "ci-tools")["context"]
    )
    print("CONTEXT_MEASUREMENT " + json.dumps(measured))


def test_job_documentation_links(repository_context):
    """The job request contract links its requirement, implementation and tests."""
    root, _ = repository_context
    requirements = section(root, "requirements", "ci-tools")
    record = section(root, "module_requirements", "ci-tools")["job-01"]
    assert record["source"] == "ci/docs/design/job.yml"
    assert record["parent"] == "sys01-05"
    assert "ci/ci_tools/execution/job.py::load_job" in record["implemented_by"]
    assert record["verified_by"]
    assert "job-01" in requirements["sys01-05"]["derived_requirements"]
    assert all(identity.startswith("sys") for identity in requirements)
    assert all(
        not identity.startswith("sys")
        for identity in section(root, "module_requirements", "ci-tools")
    )


def test_product_requirements_remain_separate(checkout):
    """context-01: independent products can use identical requirement IDs."""
    define_products(checkout)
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
        product = "tools" if prefix else "demo"
        requirements = section(checkout, "requirements", product)
        record = section(checkout, "module_requirements", product)["example-01"]
        assert record["source"] == prefix + "docs/requirements/example.yml"
        assert record["implemented_by"] == [prefix + "src/example.py::run"]
        assert record["verified_by"] == [
            {"source": prefix + "tests/test_example.py", "line": 2, "test": "test_run"}
        ]
        assert requirements["sys-01"]["derived_requirements"] == ["example-01"]
    write(
        checkout,
        "ci/docs/requirements/example.yml",
        "component: example\nrequirements:\n  - id: example-01\n"
        "    text: Example behavior\n    parent: sys-99\n",
    )
    with pytest.raises(ValueError, match="Unknown or duplicate requirement"):
        generate(checkout)
    assert section(checkout, "module_requirements", "tools")["example-01"]["source"]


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
        "group: Example\nuse_cases:\n"
        "  - id: uc01-01\n    title: Run example\n    actor: Developer\n"
        "    steps: [Receive the operation result.]\n"
        "  - id: uc01-02\n    title: Run another example\n    actor: Developer\n"
        "    steps: [Receive another operation result.]\n",
    )


def test_use_case_parent_and_test_links(checkout):
    """context-02: Derive links from single and multiple parents and test docstrings."""
    define_products(checkout)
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
    write(
        checkout,
        "ci/features/example.feature",
        "Feature: Example\n  @verifies.uc01-02\n  Scenario: Run another example\n"
        "    Given a valid request\n",
    )
    generate(checkout)
    for prefix in ("", "ci/"):
        product = "tools" if prefix else "demo"
        group = section(checkout, "use-cases", product)["uc01-example"]
        first, second = group["use_cases"]
        assert first["system_requirements"] == ["sys-01", "sys-02"]
        assert first["declared_tests"] == [
            {"source": prefix + "tests/integration/test_example.py", "line": 2, "test": "test_run"}
        ]
        assert second["system_requirements"] == ["sys-02"]
        if prefix:
            assert second["declared_tests"] == [
                {
                    "source": "ci/features/example.feature",
                    "line": 3,
                    "test": "Run another example",
                }
            ]
        else:
            assert second["declared_tests"] == []
        assert group["source"] == prefix + "docs/use-cases/uc01-example.yml"
        assert set(first) == {"id", "title", "system_requirements", "declared_tests"}
        assert set(second) == set(first)
    write(
        checkout,
        "ci/docs/requirements/system.yml",
        "requirements:\n  - id: sys-01\n    text: Unlinked\n",
    )
    generate(checkout)
    cases = section(checkout, "use-cases", "tools")["uc01-example"]["use_cases"]
    assert cases[1]["system_requirements"] == []
    write(
        checkout,
        "ci/docs/requirements/system.yml",
        "requirements:\n  - id: sys-01\n    text: Unlinked\n"
        "  - id: sys-03\n    text: New behavior\n    parent: uc01-02\n",
    )
    generate(checkout)
    cases = section(checkout, "use-cases", "tools")["uc01-example"]["use_cases"]
    assert cases[0]["system_requirements"] == []
    assert cases[1]["system_requirements"] == ["sys-03"]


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
        ("steps: [Receive the operation result.]", "steps: ['']"),
        ("steps: [Receive the operation result.]", "steps: []"),
        ("steps: [Receive the operation result.]", "goal: Example\n    steps: [Run]"),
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
    with pytest.raises(ValueError):
        generate(checkout)


def test_duplicate_group_number(checkout):
    """context-02: A group number identifies only one source file per product."""
    write_use_cases(checkout)
    path = checkout / "docs/use-cases/uc01-example.yml"
    write(checkout, "docs/use-cases/uc01-other.yml", path.read_text())
    with pytest.raises(ValueError, match="Duplicate use-case group"):
        generate(checkout)


def test_current_use_case_navigation(repository_context):
    """context-02: Index every authored case and its exact system requirement links."""
    root, _ = repository_context
    docs = root / "ci/docs"
    expected = {}
    for path in sorted((docs / "use-cases").glob("*.yml")):
        authored = yaml.safe_load(path.read_text(encoding="utf-8"))
        expected[path.stem] = {
            "source": path.relative_to(root).as_posix(),
            "cases": [(case["id"], case["title"]) for case in authored["use_cases"]],
        }

    parents = {identity: [] for group in expected.values() for identity, _ in group["cases"]}
    for path in sorted((docs / "requirements").glob("sys*.yml")):
        authored = yaml.safe_load(path.read_text(encoding="utf-8"))
        for requirement in authored["requirements"]:
            parent = requirement.get("parent", [])
            for identity in [parent] if isinstance(parent, str) else parent:
                parents[identity].append(requirement["id"])

    cases = section(root, "use-cases", "ci-tools")
    assert set(cases) == set(expected)
    for name, group in expected.items():
        actual = cases[name]
        assert actual["source"] == group["source"]
        assert [(case["id"], case["title"]) for case in actual["use_cases"]] == group["cases"]
        for case in actual["use_cases"]:
            assert case["system_requirements"] == sorted(parents[case["id"]])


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
    record = section(checkout, "modules")["geometry"]
    assert {item["source"] for item in record} == {"src/pkg/shape.py", "src/pkg/other.py"}
    assert read(checkout, "_manifest.yml")["schema_version"] == 5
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
    source = section(checkout, "modules")["shape"][0]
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
        record = section(checkout, "modules")[name][0]
        assert record["tested_by"] == ["tests/unit/test_shape.py"]
        assert "implements" not in record and "candidate_tests" not in record
    test = section(checkout, "tests")["shape"][0]
    assert test["tests"] == ["src/pkg/other.py", "src/pkg/shape.py::make_shape"]
    assert set(test) == {"source", "purpose", "tests", "cases"}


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


def test_run_record_direct_traceability(repository_context):
    """context-05: Actual run-record and run-history tests have explicit software subjects."""
    root, _ = repository_context
    for component in ("run-record", "run-history"):
        record = section(root, "modules", "ci-tools")[component][0]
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
    shape = section(checkout, "modules")["shape"][0]
    other = section(checkout, "modules")["other"][0]
    assert shape["implements"] == ["sys-01"]
    assert shape["depends_on"] == ["src/pkg/other.py"]
    assert other["used_by"] == ["src/pkg/shape.py"]
    assert shape["tested_by"] == ["tests/unit/test_shape.py"]
    requirement = section(checkout, "requirements")["sys-01"]
    assert requirement["source"] == "docs/requirements/system.yml"
    assert requirement["implemented_by"] == ["src/pkg/shape.py"]
    assert requirement["verified_by"] == [{"source": "tests/unit/test_shape.py"}]


def test_source_sections_use_exact_product_paths(checkout):
    """context-03: Index supported source paths and exclude unrelated YAML."""
    define_products(checkout)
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
    assert section(checkout, "requirements", "tools")["sys-01"]["source"] == (
        "ci/docs/requirements/system.yml"
    )
    assert section(checkout, "tests", "tools")["shape"][0]["source"] == "ci/features/steps/shape.py"
    assert any(
        item["source"] == "ci/docs/api.yml" for item in section(checkout, "architecture", "tools")
    )
    assert any(
        item["source"] == "docs/api.yml" for item in section(checkout, "architecture", "demo")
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
        "  - id: sys01-01\n    text: Execute a job\n    parent: uc01-01\n"
    )
    second = (
        "group: Reporting\ndescription: Report work.\nrequirements:\n"
        "  - id: sys02-01\n    text: Report the result\n    parent: uc01-01\n"
    )
    write(checkout, "docs/requirements/sys01-execution.yml", first)
    write(checkout, "docs/requirements/sys02-reporting.yml", second)
    write(
        checkout,
        "docs/design/example.yml",
        "component: example\nrequirements:\n  - id: example-01\n"
        "    text: Execute\n    parent: [sys01-01, sys02-01]\n",
    )
    generate(checkout)
    requirements = section(checkout, "requirements")
    assert set(requirements) == {"sys01-01", "sys02-01", "REQ_SHAPE"}
    module_requirements = section(checkout, "module_requirements")
    assert set(module_requirements) == {"example-01", "DES_SHAPE"}
    assert requirements["sys01-01"]["source"] == "docs/requirements/sys01-execution.yml"
    assert requirements["sys01-01"]["derived_requirements"] == ["example-01"]
    assert requirements["sys02-01"]["derived_requirements"] == ["example-01"]
    assert module_requirements["example-01"]["parent"] == ["sys01-01", "sys02-01"]
    cases = section(checkout, "use-cases")["uc01-example"]["use_cases"]
    assert cases[0]["system_requirements"] == ["sys01-01", "sys02-01"]
    before = (checkout / "build/context/_manifest.yml").read_bytes()
    write(checkout, "docs/requirements/sys03-other.yml", first)
    with pytest.raises(ValueError, match="Invalid or duplicate requirement ID"):
        generate(checkout)
    assert (checkout / "build/context/_manifest.yml").read_bytes() == before


def test_duplicate_system_group_number(checkout):
    """context-02: A numbered system requirement group identifies one source file."""
    for name, identity in (("execution", "sys01-01"), ("other", "sys01-02")):
        write(
            checkout,
            f"docs/requirements/sys01-{name}.yml",
            f"group: Example\ndescription: Behavior.\nrequirements:\n"
            f"  - id: {identity}\n    text: Behavior\n",
        )
    with pytest.raises(ValueError, match="Duplicate system requirement group"):
        generate(checkout)


def test_product_names_and_nested_roots(checkout):
    """Discover named projects rather than treating a special directory as a product."""
    define_products(checkout)
    write(checkout, "ci/src/tool.py", '"""Tool."""\n')
    write(checkout, "plugins/extra/pyproject.toml", '[project]\nname = "extra-tools"\n')
    write(checkout, "plugins/extra/src/tool.py", '"""Extra tool."""\n')
    generate(checkout)
    assert read(checkout, "_catalog.yml")["products"] == [
        {"name": "demo", "root": "."},
        {"name": "tools", "root": "ci"},
        {"name": "extra-tools", "root": "plugins/extra"},
    ]
    assert section(checkout, "modules", "tools")["tool"][0]["source"] == "ci/src/tool.py"
    assert section(checkout, "modules", "extra-tools")["tool"][0]["source"] == (
        "plugins/extra/src/tool.py"
    )
    assert "tool" not in section(checkout, "modules", "demo")


@pytest.mark.parametrize(
    "parent", ["[]", "[sys01-01, sys01-01]", "[sys01-01, sys99-01]", "[uc01-01]"]
)
def test_invalid_module_requirement_parents(checkout, parent):
    """context-02: Reject empty, duplicate, unknown and non-system parent links."""
    write(
        checkout,
        "docs/requirements/sys01-execution.yml",
        "group: Execution\ndescription: Run work.\nrequirements:\n"
        "  - id: sys01-01\n    text: Execute a job\n",
    )
    write(
        checkout,
        "docs/design/example.yml",
        "component: example\nrequirements:\n  - id: example-01\n"
        f"    text: Execute\n    parent: {parent}\n",
    )
    with pytest.raises(ValueError):
        generate(checkout)


def test_individual_test_navigation(checkout):
    """context-07, sys07-07: Index individual test intent and named requirement links without imports."""
    write(
        checkout,
        "docs/requirements/system.yml",
        "requirements:\n  - id: sys-01\n    text: Example behavior\n"
        "  - id: sys-02\n    text: Another behavior\n",
    )
    write(
        checkout,
        "tests/test_cases.py",
        '''import pytest
raise RuntimeError("Do not import")

@pytest.mark.parametrize("value", [1, 2, 3])
def test_one(value):
    """sys-01, sys-02: Check the result for each value."""

def test_missing():
    pass

class TestGroup:
    def test_method(self):
        """Check another result."""

def helper():
    def test_nested():
        pass
''',
    )
    generate(checkout)
    cases = section(checkout, "tests")["cases"][0]["cases"]
    assert [case["name"] for case in cases] == [
        "test_one",
        "test_missing",
        "TestGroup.test_method",
    ]
    assert cases[0]["purpose"] == "Check the result for each value."
    assert cases[0]["parametrized"] is True
    assert cases[0]["verifies"] == ["sys-01", "sys-02"]
    assert cases[1]["purpose"] is None
    assert cases[1]["verifies"] == []
    assert cases[2]["purpose"] == "Check another result."
    assert cases[2]["verifies"] == []
    for identity in ("sys-01", "sys-02"):
        assert section(checkout, "requirements")[identity]["verified_by"] == [
            {"source": "tests/test_cases.py", "line": 5, "test": "test_one"}
        ]


def test_feature_scenarios_are_indexed(checkout):
    """context-07, sys07-07: Index Gherkin scenarios, not step helpers or docstring contents."""
    write(
        checkout,
        "docs/requirements/system.yml",
        "requirements:\n  - id: sys-01\n    text: Example behavior\n",
    )
    write(
        checkout,
        "features/example.feature",
        "Feature: Example behavior\n"
        "  @verifies.sys-01\n"
        "  Scenario: Execute one job\n"
        "    Given an example\n"
        '      """\n'
        "      Scenario: Not a scenario\n"
        '      """\n'
        "  Scenario Outline: Reject <input>\n"
        "    Given <input>\n"
        "    Examples:\n"
        "      | input |\n"
        "      | bad   |\n",
    )
    generate(checkout)
    record = section(checkout, "tests")["example"][0]
    assert record["purpose"] == "Example behavior"
    assert record["cases"] == [
        {
            "name": "Execute one job",
            "line": 3,
            "purpose": "Execute one job",
            "verifies": ["sys-01"],
        },
        {
            "name": "Reject <input>",
            "line": 8,
            "purpose": "Reject <input>",
            "parametrized": True,
            "verifies": [],
        },
    ]
    assert section(checkout, "requirements")["sys-01"]["verified_by"] == [
        {"source": "features/example.feature", "line": 3, "test": "Execute one job"}
    ]


def test_authored_tests_have_intent(repository_context):
    """context-07: Every authored repository test has an indexed purpose."""
    root, _ = repository_context
    index = read(root, "tests.yml")["products"]
    for components in index.values():
        for files in components.values():
            for record in files:
                for case in record.get("cases", []):
                    assert case["purpose"], (record["source"], case["name"])


def test_class_methods_have_qualified_requirement_links(checkout):
    """context-04, context-05: Identical method names must link to distinct classes."""
    write(
        checkout,
        "docs/requirements/system.yml",
        "requirements:\n  - id: sys-01\n    text: Shape behavior\n",
    )
    write(
        checkout,
        "docs/requirements/example.yml",
        "component: example\nrequirements:\n  - id: example-01\n"
        "    text: Build shape\n    parent: sys-01\n",
    )
    write(
        checkout,
        "src/pkg/shape.py",
        '''"""Shape.

---
kind: implementation
component: geometry
purpose: Build shapes.
---
"""

class First:
    def run(self):
        """Implements example-01."""

class Second:
    def run(self):
        """Implements example-01."""

    class Nested:
        def run(self):
            """Implements example-01."""

class _Internal:
    def _check(self):
        """Implements example-01."""
''',
    )
    generate(checkout)
    module = section(checkout, "modules")["geometry"][0]
    assert module["symbols"] == [
        "First",
        "First.run",
        "Second",
        "Second.run",
        "Second.Nested",
        "Second.Nested.run",
    ]
    requirement = section(checkout, "module_requirements")["example-01"]
    assert requirement["implemented_by"] == [
        "src/pkg/shape.py::First.run",
        "src/pkg/shape.py::Second.Nested.run",
        "src/pkg/shape.py::Second.run",
        "src/pkg/shape.py::_Internal._check",
    ]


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
