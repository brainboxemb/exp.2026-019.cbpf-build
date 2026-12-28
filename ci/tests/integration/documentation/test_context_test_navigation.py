"""
---
kind: tests
component: context
purpose: Index individual software tests, feature scenarios and class methods.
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
from ci.tests.support.context_files import section, write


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
