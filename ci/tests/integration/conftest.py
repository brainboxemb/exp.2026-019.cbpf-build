"""
---
kind: test_support
component: integration
purpose: Provide the shared mock CI environment to pytest integration scenarios.
subject: ci/tests/integration
context:
  architecture: ci/docs/architecture/execution.md
---
"""

import pytest

from ci.tests.support.mock_ci import mock_ci_environment


@pytest.fixture
def mock_ci(tmp_path):
    """Run each command scenario in an isolated CI environment."""
    with mock_ci_environment(tmp_path) as environment:
        yield environment
