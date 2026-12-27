"""
---
kind: tests
component: merge
purpose: "Verify allowed merge routes."
tests:
  - ci/ci_tools/repository/merge/policy.py
context:
  architecture: ci/docs/architecture/execution.md
---
"""

# Call the merge policy directly with source and target branch names.
# Check the allowed merge methods and refusal of wrong routes or cross-repo PRs.

import pytest

from ci.ci_tools.repository.merge.policy import merge_method


def test_merge_routes():
    """Verify the supported merge routes independently of build execution."""
    assert merge_method("feature/initial-ci", "dev") == "squash"
    assert merge_method("dev", "main") == "merge"
    with pytest.raises(ValueError):
        merge_method("feature/initial-ci", "main")
    with pytest.raises(ValueError):
        merge_method("feature/initial-ci", "dev", same_repository=False)
