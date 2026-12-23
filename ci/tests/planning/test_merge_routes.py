"""Verify allowed merge routes.

---
kind: tests
component: policy
purpose: "Verify allowed merge routes."
context:
  architecture: ci/docs/architecture/execution.md
---
"""

import pytest
from ci.ci_tools.repository.merge_policy import merge_method


def test_merge_routes():
    """Verify the supported merge routes independently of build execution."""
    assert merge_method("feature/initial-ci", "dev") == "squash"
    assert merge_method("dev", "main") == "merge"
    with pytest.raises(ValueError):
        merge_method("feature/initial-ci", "main")
