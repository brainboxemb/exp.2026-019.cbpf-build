"""Validate the small command vocabulary; never interpret shell text.

---
kind: implementation
component: request
purpose: "Validate the small command vocabulary; never interpret shell text."
context:
  architecture: ci/docs/architecture.md
---
"""

import re
from dataclasses import dataclass

from ..execution.job_selection import parse_selection


@dataclass(frozen=True)
class Request:
    """One validated operation and its positional parameters."""

    action: str
    args: tuple[str, ...]


def parse(text: str) -> Request:
    """Accept an exact single-line /ci request, rejecting extra arguments.

    Implements commands-03.
    """
    if len(text) > 512 or "\n" in text.strip() or "\r" in text.strip():
        raise ValueError("Expected one short command line")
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
        and len(args) == 3
        and positive(args[0])
        and re.fullmatch(r"[0-9a-f]{40}", args[1])
        and args[2] in ("preview", "apply")
    ):
        pass
    elif action == "job" and (
        (
            len(args) >= 3
            and args[0] == "pr"
            and positive(args[1])
            and re.fullmatch(r"[0-9a-f]{40}", args[2])
        )
        or (len(args) >= 2 and args[0] == "dev" and re.fullmatch(r"[0-9a-f]{40}", args[1]))
        or (len(args) == 2 and args[0] == "main" and re.fullmatch(r"[0-9a-f]{40}", args[1]))
    ):
        tail = args[3:] if args[0] == "pr" else args[2:]
        if tail and tail != ["custom"]:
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
    return Request(action, tuple(args))


def authorize(event: dict, event_name: str, attempt: str) -> str:
    """Only the personal repository owner may request operations.

    Check GitHub event identity, not text, author association or supplied input.
    Re-running an old event never repeats a potentially mutating command.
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
