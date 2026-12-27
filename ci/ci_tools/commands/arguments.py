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

import argparse
import re
from dataclasses import dataclass
from enum import StrEnum
from functools import cache

from ..execution.job_selection import parse_selection
from ..reporting.build_trigger import validate_reason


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


class CommandParser(argparse.ArgumentParser):
    """Report invalid remote input without printing help or exiting the process."""

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, add_help=False, allow_abbrev=False, **kwargs)

    def error(self, message: str) -> None:
        """Return a syntax error to the command handler."""
        raise ValueError(message)


def _positive_id(value: str) -> int:
    if not re.fullmatch(r"[1-9][0-9]{0,18}", value):
        raise argparse.ArgumentTypeError("Expected a positive numeric ID")
    return int(value)


def _revision(value: str) -> str:
    if not re.fullmatch(r"[0-9a-f]{40}", value):
        raise argparse.ArgumentTypeError("Expected a full lowercase commit SHA")
    return value


def _head_or_check(value: str) -> str:
    return value if value == "check" else _revision(value)


def _branch(value: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,199}", value):
        raise argparse.ArgumentTypeError("Invalid branch name")
    return value


def _tag(value: str) -> str:
    if not re.fullmatch(r"v[A-Za-z0-9][A-Za-z0-9._+-]{0,63}", value):
        raise argparse.ArgumentTypeError("Expected a version tag")
    return value


def _job(args: argparse.Namespace) -> JobArguments:
    target = JobTarget(args.target)
    revision = args.revision
    tail = args.tail
    # PR and DEV allow an optional SHA before a free workflow selection.
    if tail and re.fullmatch(r"[0-9a-f]{40}", tail[0]):
        revision, tail = tail[0], tail[1:]
    if not tail:
        return JobArguments(target, args.pr, revision, JobMode.STANDARD, None)
    if tail == ["custom"]:
        return JobArguments(target, args.pr, revision, JobMode.CUSTOM, None)
    selection = " ".join(tail)
    parse_selection(selection)
    return JobArguments(target, args.pr, revision, JobMode.SELECTION, selection)


def _merge(args: argparse.Namespace) -> MergeArguments:
    # Preserve the original short "check" form and require a mode after a SHA.
    if args.head in (None, "check"):
        if args.mode is not None:
            raise ValueError("A merge mode requires a commit SHA")
        return MergeArguments(args.number, None, args.head == "check")
    if args.mode is None:
        raise ValueError("A merge SHA requires check, preview or apply")
    return MergeArguments(args.number, args.head, args.mode != "apply")


def _cleanup(args: argparse.Namespace) -> CleanupArguments:
    target = (args.branch, args.revision) if args.branch is not None else None
    return CleanupArguments(args.mode == "apply", target)


def _attempt(args: argparse.Namespace) -> AttemptArguments:
    return AttemptArguments(args.run, args.attempt)


def _release(args: argparse.Namespace) -> ReleaseArguments:
    return ReleaseArguments(_attempt(args), args.revision, args.tag, args.mode == "draft")


def _add_attempt(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("run", type=_positive_id)
    parser.add_argument("attempt", type=_positive_id)
    parser.set_defaults(factory=_attempt)


@cache
def _parser() -> CommandParser:
    parser = CommandParser(prog="/ci")
    commands = parser.add_subparsers(required=True)

    job = commands.add_parser("job")
    targets = job.add_subparsers(dest="target", required=True)
    job.set_defaults(factory=_job, pr=None, revision=None, tail=())
    for target in JobTarget:
        source = targets.add_parser(target.value)
        source.add_argument("--reason", nargs=argparse.REMAINDER)
        if target is JobTarget.PR:
            source.add_argument("pr", type=_positive_id)
        if target is JobTarget.MAIN:
            source.add_argument("revision", nargs="?", type=_revision)
        else:
            source.add_argument("tail", nargs="*")

    merge = commands.add_parser("merge")
    merge.add_argument("number", type=_positive_id)
    merge.add_argument("head", nargs="?", type=_head_or_check)
    merge.add_argument("mode", nargs="?", choices=("check", "preview", "apply"))
    merge.set_defaults(factory=_merge)

    cleanup = commands.add_parser("cleanup")
    cleanup.set_defaults(factory=_cleanup, branch=None, revision=None)
    modes = cleanup.add_subparsers(required=True)
    for mode in ("preview", "apply"):
        modes.add_parser(mode).set_defaults(mode=mode)
    branch = modes.add_parser("branch")
    branch.add_argument("branch", type=_branch)
    branch.add_argument("revision", type=_revision)
    branch.add_argument("mode", choices=("preview", "apply"))

    build = commands.add_parser("build")
    _add_attempt(build.add_subparsers(required=True).add_parser("store"))
    for action in ("publish", "timing"):
        _add_attempt(commands.add_parser(action))

    release = commands.add_parser("release")
    release.add_argument("mode", choices=("prepare", "draft"))
    _add_attempt(release)
    release.add_argument("revision", type=_revision)
    release.add_argument("tag", type=_tag)
    release.set_defaults(factory=_release)
    return parser


def parse_arguments(
    action: CommandAction, tokens: tuple[str, ...]
) -> tuple[CommandArguments, str | None]:
    """Read typed command arguments and the optional final job reason."""
    parsed = _parser().parse_args([action.value, *tokens])
    values = getattr(parsed, "reason", None)
    reason = None
    if values is not None:
        if len(values) != 1 or values[0] == "--reason":
            raise ValueError("Supply one final --reason argument")
        reason = validate_reason(values[0])
        if reason is None:
            raise ValueError("Reason must not be empty")
    return parsed.factory(parsed), reason
