"""
---
kind: tests
component: context
purpose: Index module, requirement, design and product relationships.
tests:
  - ci/ci_tools/documentation/context.py
  - ci/ci_tools/documentation/context_sources.py
context:
  architecture: ci/docs/architecture/publication.md
  requirements: ci/docs/design/context.yml
---
"""

import pytest

from ci.ci_tools.documentation.context import generate
from ci.tests.support.context_files import define_products, read, section, write, write_use_cases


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
