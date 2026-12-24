"""Attach the authored test intent to native JUnit evidence.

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


@pytest.fixture
def record_case(
    request: pytest.FixtureRequest, record_property: Callable[[str, object], None]
) -> Callable[[str], None]:
    """Record stable case identity, requirement and the owning test docstring.

    Keep the intent in the test itself. Parameterized invocations share that
    intent, but pytest retains their separate execution identities and results.
    """

    def record(case_id: str) -> None:
        intent = getdoc(request.function)
        assert intent, f"{request.node.nodeid}: missing test intent"
        requirement, separator, _ = intent.splitlines()[0].partition(": ")
        assert separator and requirement, "Missing requirement ID on first docstring line"
        record_property("scenario_id", case_id)
        record_property("verifies", requirement)
        record_property("intent", intent)

    return record
