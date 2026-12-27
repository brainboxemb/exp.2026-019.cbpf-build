"""
---
kind: implementation
component: request
purpose: >-
  Check that a /ci command comes from the repository owner, then parse its name and arguments.
  Do not execute shell commands here.
context:
  architecture: ci/docs/architecture/commands.md
  requirements: ci/docs/design/commands.yml
---
"""

import re
import shlex
from dataclasses import dataclass, field

from ..reporting.build_trigger import validate_reason
from .arguments import CommandAction, CommandArguments, parse_arguments


@dataclass(frozen=True)
class Request:
    """Keep the original command tokens and their checked, typed arguments.

    The report keeps action, args and reason in their original format.
    Authorization and current source identity still need separate checks.
    """

    action: CommandAction
    args: tuple[str, ...]
    reason: str | None = None
    arguments: CommandArguments = field(init=False)

    def __post_init__(self) -> None:
        action = CommandAction(self.action)
        object.__setattr__(self, "action", action)
        object.__setattr__(self, "arguments", parse_arguments(action, self.args))

    def to_report(self) -> dict:
        """Return the original command fields, without the internal argument objects."""
        return {"action": self.action.value, "args": self.args, "reason": self.reason}


def parse(text: str) -> Request:
    """Read one /ci command and delegate its arguments to the standard parser.

    Implements commands-03.
    Implements commands-05.
    Implements commands-07.
    Implements commands-08.

    Args:
        text: Owner command, at most 512 characters, with no embedded line
            breaks after stripping outer whitespace.

    Returns:
        A Request with the original tokens and typed command arguments.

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
    # Keep original whitespace-separated tokens for the existing command report.
    parts = text.split()
    if len(parts) < 2 or parts[0] != "/ci":
        raise ValueError("Expected /ci COMMAND")
    action, *args = parts[1:]
    return Request(CommandAction(action), tuple(args), reason)


def authorize(event: dict, event_name: str, attempt: str) -> str:
    """Read the command only from the repository owner's first run attempt.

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
