"""
---
kind: test_support
component: verification
purpose: Attach authored test intent and requirement identity to native JUnit evidence.
subject: ci/tests
context:
  verification: ci/docs/operations.md#test-a-change
---
"""

from collections.abc import Callable
from inspect import getdoc

import pytest

from ci.ci_tools.documentation.context_sources import split_test_intent


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Attach declared requirements to every collected CI pytest case.

    Pytest retains the individual parameterized case names and actual outcomes.
    Add only authored IDs; do not infer coverage or copy the scenario text.
    Collection happens before setup, so failed and skipped cases also carry IDs.
    """
    for item in items:
        if isinstance(item, pytest.Function):
            identities, _ = split_test_intent(getdoc(item.function) or "")
            if identities:
                item.user_properties.append(("verifies", ", ".join(identities)))


@pytest.fixture
def record_case(
    request: pytest.FixtureRequest, record_property: Callable[[str, object], None]
) -> Callable[[str], None]:
    """Record an optional scenario ID and its full authored test description.

    Keep the intent in the test itself. Parameterized invocations share that
    intent, but pytest retains their separate execution identities and results.
    """

    def record(case_id: str) -> None:
        intent = getdoc(request.function)
        assert intent, f"{request.node.nodeid}: missing test intent"
        identities, _ = split_test_intent(intent)
        assert identities, "Missing requirement ID on first docstring line"
        record_property("scenario_id", case_id)
        record_property("intent", intent)

    return record


@pytest.fixture
def job_checkout(tmp_path):
    """Provide independent workflow files and a standard PR request for job tests."""
    root = tmp_path / "source"
    workflows = root / ".woodpecker"
    workflows.mkdir(parents=True)
    for name in ("selected", "other"):
        (workflows / f"{name}.yml").write_text("skip_clone: true\nsteps: []\n")
    (root / ".ci").mkdir(parents=True)
    (root / ".ci/pr.yml").write_text(
        "workflows: [selected]\nparameters: {SELECTION: 'tests/test_one.py::test_a'}\n"
    )
    return root
