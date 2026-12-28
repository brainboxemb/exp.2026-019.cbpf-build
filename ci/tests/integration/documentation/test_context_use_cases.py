"""
---
kind: tests
component: context
purpose: Index use cases and reject inconsistent use-case groups.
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
from ci.tests.support.context_files import define_products, section, write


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
