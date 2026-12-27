"""
---
kind: implementation
component: request
purpose: >-
  Convert command arguments to typed job, merge, cleanup, run and release requests.
  Reject invalid numbers, commit SHAs and modes before executing a command.
context:
  architecture: ci/docs/architecture/commands.md
  requirements: ci/docs/design/commands.yml
---
"""

import re
from dataclasses import dataclass
from enum import StrEnum
from typing import Self

from ..execution.job_selection import parse_selection

INVALID_ARGUMENTS = "Unknown command or invalid arguments; see remote command reference"


def _positive(value: str) -> bool:
    return re.fullmatch(r"[1-9][0-9]{0,18}", value) is not None


def _sha(value: str) -> bool:
    return re.fullmatch(r"[0-9a-f]{40}", value) is not None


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

    @classmethod
    def from_tokens(cls, tokens: tuple[str, ...]) -> Self:
        """Check the target, optional SHA and the selected job mode."""
        if not tokens:
            raise ValueError(INVALID_ARGUMENTS)
        target = JobTarget(tokens[0])
        pr = None
        if target is JobTarget.PR:
            if len(tokens) < 2 or not _positive(tokens[1]):
                raise ValueError(INVALID_ARGUMENTS)
            pr = int(tokens[1])
        tail = tokens[2:] if pr is not None else tokens[1:]
        expected = None
        if tail and _sha(tail[0]):
            expected, tail = tail[0], tail[1:]
        if target is JobTarget.MAIN and tail:
            raise ValueError("MAIN always uses the standard job")
        if not tail:
            return cls(target, pr, expected, JobMode.STANDARD, None)
        if tail == ("custom",):
            return cls(target, pr, expected, JobMode.CUSTOM, None)
        selection = " ".join(tail)
        parse_selection(selection)
        return cls(target, pr, expected, JobMode.SELECTION, selection)


@dataclass(frozen=True)
class MergeArguments:
    """A PR number, optional exact head and whether to preview the merge."""

    number: int
    expected_head: str | None
    dry_run: bool

    @classmethod
    def from_tokens(cls, tokens: tuple[str, ...]) -> Self:
        """Read the PR number and optional reviewed head and preview mode."""
        if not tokens or not _positive(tokens[0]):
            raise ValueError(INVALID_ARGUMENTS)
        number = int(tokens[0])
        if len(tokens) == 1:
            return cls(number, None, False)
        if len(tokens) == 2 and tokens[1] == "check":
            return cls(number, None, True)
        if len(tokens) == 3 and _sha(tokens[1]) and tokens[2] in ("check", "preview", "apply"):
            return cls(number, tokens[1], tokens[2] != "apply")
        raise ValueError(INVALID_ARGUMENTS)


@dataclass(frozen=True)
class CleanupArguments:
    """Preview or apply cleanup, optionally for one reviewed branch and SHA."""

    apply: bool
    target: tuple[str, str] | None

    @classmethod
    def from_tokens(cls, tokens: tuple[str, ...]) -> Self:
        """Read automatic or targeted cleanup mode and check the branch name and SHA."""
        if tokens in (("preview",), ("apply",)):
            return cls(tokens[0] == "apply", None)
        if (
            len(tokens) == 4
            and tokens[0] == "branch"
            and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,199}", tokens[1])
            and _sha(tokens[2])
            and tokens[3] in ("preview", "apply")
        ):
            return cls(tokens[3] == "apply", (tokens[1], tokens[2]))
        raise ValueError(INVALID_ARGUMENTS)


@dataclass(frozen=True)
class AttemptArguments:
    """Identify one existing GitHub Actions run and attempt."""

    run: int
    attempt: int

    @classmethod
    def from_tokens(cls, tokens: tuple[str, ...]) -> Self:
        """Read two positive numbers identifying a run and attempt."""
        if len(tokens) != 2 or not all(map(_positive, tokens)):
            raise ValueError(INVALID_ARGUMENTS)
        return cls(int(tokens[0]), int(tokens[1]))


@dataclass(frozen=True)
class ReleaseArguments:
    """Prepare or draft a release from one verified MAIN build."""

    attempt: AttemptArguments
    revision: str
    tag: str
    draft: bool

    @classmethod
    def from_tokens(cls, tokens: tuple[str, ...]) -> Self:
        """Check the mode, run and attempt, MAIN SHA and release tag."""
        if (
            len(tokens) != 5
            or tokens[0] not in ("prepare", "draft")
            or not _sha(tokens[3])
            or not re.fullmatch(r"v[A-Za-z0-9][A-Za-z0-9._+-]{0,63}", tokens[4])
        ):
            raise ValueError(INVALID_ARGUMENTS)
        attempt = AttemptArguments.from_tokens(tokens[1:3])
        return cls(attempt, tokens[3], tokens[4], tokens[0] == "draft")


CommandArguments = (
    JobArguments | MergeArguments | CleanupArguments | AttemptArguments | ReleaseArguments
)


def parse_arguments(action: CommandAction, tokens: tuple[str, ...]) -> CommandArguments:
    """Choose the argument type and validate the command once."""
    match action:
        case CommandAction.JOB:
            return JobArguments.from_tokens(tokens)
        case CommandAction.MERGE:
            return MergeArguments.from_tokens(tokens)
        case CommandAction.CLEANUP:
            return CleanupArguments.from_tokens(tokens)
        case CommandAction.RELEASE:
            return ReleaseArguments.from_tokens(tokens)
        case CommandAction.BUILD:
            if not tokens or tokens[0] != "store":
                raise ValueError(INVALID_ARGUMENTS)
            return AttemptArguments.from_tokens(tokens[1:])
        case CommandAction.PUBLISH | CommandAction.TIMING:
            return AttemptArguments.from_tokens(tokens)
    raise ValueError(INVALID_ARGUMENTS)
