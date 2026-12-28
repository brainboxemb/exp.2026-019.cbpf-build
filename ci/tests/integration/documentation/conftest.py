"""Temporary committed source trees for context integration tests."""

import pytest

from ci.tests.support.context_files import git, write


@pytest.fixture
def checkout(tmp_path):
    git(tmp_path, "init")
    git(tmp_path, "config", "user.email", "test@example.invalid")
    git(tmp_path, "config", "user.name", "Context test")
    write(tmp_path, ".gitignore", "build/\nignored.py\n")
    write(
        tmp_path,
        "src/pkg/shape.py",
        '''"""Shape operations.

---
kind: implementation
component: geometry
purpose: Own shape construction.
context:
  requirements: docs/requirements.md
  design: docs/design.md#DES_SHAPE
---
"""

raise RuntimeError("Do not import this module")

def make_shape():
    """Create a shape. Contract: :need:'''
        + chr(96)
        + "REQ_SHAPE"
        + chr(96)
        + '''."""
    return 1
''',
    )
    write(
        tmp_path,
        "tests/unit/test_shape.py",
        '''"""Shape tests."""

def test_shape(record_case):
    """Check construction."""
    record_case("CASE_SHAPE", "REQ_SHAPE")
''',
    )
    tick = chr(96) * 3
    write(
        tmp_path,
        "docs/requirements.md",
        "# Requirements\n\n" + tick + "{req} Shape\n:id: REQ_SHAPE\n\nA shape.\n" + tick + "\n",
    )
    write(
        tmp_path,
        "docs/design.md",
        "# Design\n\n"
        + tick
        + "{design} Shape\n:id: DES_SHAPE\n:satisfies: REQ_SHAPE\n"
        + tick
        + "\n\n[Requirements](requirements.md#REQ_SHAPE)\n\n::: pkg.shape\n",
    )
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-m", "fixture")
    return tmp_path
