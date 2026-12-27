"""
---
kind: implementation
component: application
purpose: "Typed command requests and job modes."
context:
  architecture: ci/docs/architecture.md
---
"""

from dataclasses import dataclass
from enum import StrEnum


class CommandAction(StrEnum):
    """Names accepted after /ci."""

    JOB = "job"
    MERGE = "merge"
    CLEANUP = "cleanup"
    BUILD = "build"
    PUBLISH = "publish"
    TIMING = "timing"
    RELEASE = "release"


class JobTarget(StrEnum):
    """The source requested by a job command."""

    PR = "pr"
    DEV = "dev"
    MAIN = "main"


class JobMode(StrEnum):
    """How a job selects its workflow files."""

    STANDARD = "standard"
    CUSTOM = "custom"
    SELECTION = "selection"


@dataclass(frozen=True)
class JobArguments:
    """A job target, optional exact source revision and workflow selection."""

    target: JobTarget
    pr: int | None
    expected_revision: str | None
    mode: JobMode
    selection: str | None


@dataclass(frozen=True)
class MergeArguments:
    """A PR number, optional exact head and whether to preview the merge."""

    number: int
    expected_head: str | None
    dry_run: bool


@dataclass(frozen=True)
class CleanupArguments:
    """Preview or apply cleanup, optionally for one reviewed branch and SHA."""

    apply: bool
    target: tuple[str, str] | None


@dataclass(frozen=True)
class AttemptArguments:
    """Identify one existing GitHub Actions run and attempt."""

    run: int
    attempt: int


@dataclass(frozen=True)
class ReleaseArguments:
    """Prepare or draft a release from one verified MAIN build."""

    attempt: AttemptArguments
    revision: str
    tag: str
    draft: bool


CommandArguments = (
    JobArguments | MergeArguments | CleanupArguments | AttemptArguments | ReleaseArguments
)


@dataclass(frozen=True)
class Request:
    """Keep the original command tokens and their checked, typed arguments.

    The report keeps action, args and reason in their original format.
    Authorization and current source identity still need separate checks.
    """

    action: CommandAction
    args: tuple[str, ...]
    reason: str | None
    arguments: CommandArguments

    def to_report(self) -> dict:
        """Return the original command fields, without the internal argument objects."""
        return {"action": self.action.value, "args": self.args, "reason": self.reason}
