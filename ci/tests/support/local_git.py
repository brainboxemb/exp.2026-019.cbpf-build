"""
---
kind: test_support
component: local-git
purpose: Read and update local Git repositories in storage tests.
subject: ci/tests
context:
  architecture: ci/docs/architecture/publication.md
---
"""

import subprocess


def git(root, *args):
    """Run Git in a local test repository and return its standard output."""
    return subprocess.check_output(
        ["git", *args], cwd=root, stderr=subprocess.PIPE, text=True
    ).strip()
