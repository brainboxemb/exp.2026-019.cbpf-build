"""
---
kind: test_support
component: source-verification
purpose: Export native pytest collection IDs and requirement properties for source-index comparison.
subject: ci/tests
context:
  verification: ci/docs/operations.md#test-a-change
---
"""

import json
from pathlib import Path

import pytest


def pytest_addoption(parser: pytest.Parser) -> None:
    """Accept an explicit output file when the regression test requests collection data."""
    parser.addoption("--ci-collection-report", type=Path)


def pytest_collection_finish(session: pytest.Session) -> None:
    """Write collected node IDs after the CI requirement hook has attached properties."""
    destination = session.config.getoption("--ci-collection-report")
    if destination is None:
        return
    records = [
        {
            "nodeid": item.nodeid,
            "verifies": [value for name, value in item.user_properties if name == "verifies"],
        }
        for item in session.items
    ]
    destination.write_text(json.dumps(records), encoding="utf-8")
