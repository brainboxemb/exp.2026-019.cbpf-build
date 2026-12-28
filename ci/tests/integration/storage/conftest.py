"""
---
kind: test_support
component: snapshot-fixtures
purpose: Create an empty local Git remote for snapshot tests.
subject: ci/tests/integration/storage
context:
  architecture: ci/docs/architecture/publication.md
---
"""

import pytest

from ci.tests.support.local_git import git


@pytest.fixture
def remote(tmp_path):
    """Create an empty bare remote for snapshot operations, without hosted services."""
    path = tmp_path / "remote.git"
    git(tmp_path, "init", "--bare", str(path))
    return path
