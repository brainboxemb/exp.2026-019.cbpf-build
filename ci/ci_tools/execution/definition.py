"""
---
kind: implementation
component: job
purpose: Define the current executable job files without loading YAML.
context:
  architecture: ci/docs/architecture/job.md
  requirements: ci/docs/design/job.yml
---
"""

from enum import StrEnum
from typing import Self


class JobDefinition(StrEnum):
    """The job files that can be run in the current repository."""

    PR = ".ci/pr.yml"
    DEV = ".ci/dev.yml"
    MAIN = ".ci/main.yml"
    PR_CUSTOM = "job.pr.yml"
    DEV_CUSTOM = "job.dev.yml"

    @classmethod
    def from_path(cls, path: str) -> Self:
        """Reject any file outside the five supported job definitions."""
        try:
            return cls(path)
        except ValueError as exc:
            raise ValueError("Unknown job request file") from exc
