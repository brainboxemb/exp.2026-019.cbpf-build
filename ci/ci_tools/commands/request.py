"""
---
kind: implementation
component: request
purpose: "Validate the supported command vocabulary and authorize requests before dispatch. Treat user input as data rather than shell text."
context:
  architecture: ci/docs/architecture/commands.md
  requirements: ci/docs/design/commands.yml
---
"""

import re
import shlex
from dataclasses import dataclass

from ..execution.job_selection import parse_selection
from ..reporting.build_trigger import validate_reason


@dataclass(frozen=True)
class Request:
    """Immutable parsed command, independent of the GitHub event that supplied it.

    Attributes:
        action: Operation name from the supported command vocabulary.
        args: Positional tokens in that operation's validated argument order.
        reason: Optional literal explanation for a job request.

    Construct through parse() for untrusted text. A Request alone does not prove
    that the sender was authorized or that a referenced revision still exists.
    """

    action: str
    args: tuple[str, ...]
    reason: str | None = None


def parse(text: str) -> Request:
    """Parse a /ci command without performing repository operations.

    Implements commands-03.
    Implements commands-05.
    Implements commands-07.
    Implements commands-08.

    Args:
        text: Owner command, at most 512 characters, with no embedded line
            breaks after stripping outer whitespace.

    Returns:
        An immutable Request with the operation and its validated tokens.
        Numeric IDs and revisions remain strings until execution.

    Raises:
        ValueError: Invalid syntax, unsupported operation, wrong argument count,
            invalid identifier or incompatible job selection.

    Authorization and current repository identity are checked separately.
    """
    if len(text) > 512 or "\n" in text.strip() or "\r" in text.strip():
        raise ValueError("Expected one short command line")
    reason = None
    if re.match(r"^\s*/ci\s+job(?:\s|$)", text):
        option = re.search(r"(?<!\S)--reason(?=\s|$)", text)
        if option:
            values = shlex.split(text[option.end() :])
            if len(values) != 1 or values[0] == "--reason":
                raise ValueError("Supply one final --reason argument")
            reason = validate_reason(values[0])
            if reason is None:
                raise ValueError("Reason must not be empty")
            text = text[: option.start()]
    parts = text.split()
    if len(parts) < 2 or parts[0] != "/ci":
        raise ValueError("Expected /ci COMMAND")
    action, *args = parts[1:]

    def positive(value: str) -> bool:
        return re.fullmatch(r"[1-9][0-9]{0,18}", value) is not None

    if (
        action == "cleanup"
        and args in (["preview"], ["apply"])
        or (
            action == "cleanup"
            and len(args) == 4
            and args[0] == "branch"
            and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,199}", args[1])
            and re.fullmatch(r"[0-9a-f]{40}", args[2])
            and args[3] in ("preview", "apply")
        )
        or action == "merge"
        and bool(args)
        and positive(args[0])
        and (
            len(args) == 1
            or (len(args) == 2 and args[1] == "check")
            or (
                len(args) == 3
                and re.fullmatch(r"[0-9a-f]{40}", args[1])
                and args[2] in ("check", "preview", "apply")
            )
        )
    ):
        pass
    elif action == "job" and (
        (len(args) >= 2 and args[0] == "pr" and positive(args[1]))
        or (bool(args) and args[0] in ("dev", "main"))
    ):
        _, tail = job_options(tuple(args))
        if args[0] == "main" and tail:
            raise ValueError("MAIN always uses the standard job")
        if tail and tail != ("custom",):
            parse_selection(" ".join(tail))
    elif (
        action == "build"
        and len(args) == 3
        and args[0] == "store"
        and all(map(positive, args[1:]))
        or action == "publish"
        and len(args) == 2
        and all(map(positive, args))
        or action == "timing"
        and len(args) == 2
        and all(map(positive, args))
        or action == "release"
        and len(args) == 5
        and args[0] in ("prepare", "draft")
        and all(map(positive, args[1:3]))
        and re.fullmatch(r"[0-9a-f]{40}", args[3])
        and re.fullmatch(r"v[A-Za-z0-9][A-Za-z0-9._+-]{0,63}", args[4])
    ):
        pass
    else:
        raise ValueError("Unknown command or invalid arguments; see remote command reference")
    return Request(action, tuple(args), reason)


def job_options(args: tuple[str, ...]) -> tuple[str | None, tuple[str, ...]]:
    """Extract optional explicit revision and remaining workflow selectors."""
    tail = args[2:] if args[0] == "pr" else args[1:]
    if tail and re.fullmatch(r"[0-9a-f]{40}", tail[0]):
        return tail[0], tail[1:]
    return None, tail


def authorize(event: dict, event_name: str, attempt: str) -> str:
    """Extract command text only from an authenticated first-attempt owner event.

    Args:
        event: Native GitHub event containing repository and sender identities,
            and either the created comment or manual command input.
        event_name: issue_comment or workflow_dispatch.
        attempt: Native workflow attempt string; only "1" is accepted.

    Returns:
        The original comment body or manual command input, not a parsed request.

    Raises:
        ValueError: Sender is not the personal repository owner, event is not
            supported, comment is not newly created by that sender, or attempt
            is a rerun.
        KeyError: Required native event fields are absent.

    Compare numeric GitHub identities, not user-supplied names or author
    associations. Do not execute or parse the returned text here.
    """
    repo = event["repository"]
    sender = event["sender"]
    if (
        repo["owner"]["type"] != "User"
        or sender["type"] != "User"
        or sender["id"] != repo["owner"]["id"]
    ):
        raise ValueError("Only the repository owner can execute remote commands")
    if attempt != "1":
        raise ValueError("Submit a new command instead of re-running an old request")
    if event_name == "issue_comment":
        if event["action"] != "created" or event["comment"]["user"]["id"] != sender["id"]:
            raise ValueError("Only newly created owner comments are accepted")
        return event["comment"]["body"]
    if event_name == "workflow_dispatch":
        return event["inputs"]["command"]
    raise ValueError("Unsupported command event")
