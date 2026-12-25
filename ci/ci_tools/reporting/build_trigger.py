"""
---
kind: implementation
component: build-trigger
purpose: >-
  Collect build trigger provenance from native GitHub events and authenticated command dispatch
  metadata. Render it independently of build execution so early failures remain explainable.
context:
  architecture: ci/docs/architecture/execution.md
  requirements: ci/docs/design/summary.yml
---
"""

import html
import json
import os
import re
import sys
from collections.abc import Mapping
from pathlib import Path

TRIGGERS = {
    "issue_comment": "Issue comment",
    "manual_command": "Manual workflow command",
    "manual_workflow": "Manual workflow",
    "main_update": "Automatic MAIN update",
    "promotion_candidate": "Automatic promotion candidate check",
    "promotion_verification": "Automatic verification after promotion",
    "unknown": "Unavailable",
}
ORIGIN_FIELDS = ("trigger", "requested_by", "application", "command", "reason", "source")
ATTEMPT_FIELDS = ("target", "workflow_actor", "retry_actor", "run_id", "attempt")
AUTOMATIC = {"main_update", "promotion_candidate", "promotion_verification"}


def literal(value: object, limit: int = 1024, *, allow_tab: bool = False) -> str | None:
    """Keep only bounded single-line text, without interpreting it."""
    if (
        isinstance(value, str)
        and value.strip()
        and len(value) <= limit
        and not any(
            (ord(char) < 32 and not (allow_tab and char == "\t")) or ord(char) == 127
            for char in value
        )
    ):
        return value
    return None


def validate_reason(value: object) -> str | None:
    """Accept an optional literal reason, or reject an invalid supplied value."""
    if value is None or value == "":
        return None
    reason = literal(value, 512)
    if reason is None:
        raise ValueError("Reason must be nonempty single-line text of at most 512 characters")
    return reason


def escape_cell(value: object) -> str:
    """Render external data as plain text in a Markdown table."""
    if value is None:
        return "—"
    text = html.escape(str(value)).replace("|", "&#124;")
    for char in ("\\", "`", "*", "_", "[", "]"):
        text = text.replace(char, f"&#{ord(char)};")
    return text.replace("\r", " ").replace("\n", " ")


def object_value(value: object) -> dict:
    """Treat missing or malformed optional event objects as unavailable."""
    return value if isinstance(value, dict) else {}


def source_link(repository: str, value: object) -> str | None:
    """Accept only a same-repository GitHub URL as a source request link."""
    link = literal(value)
    if (
        link is not None
        and re.fullmatch(r"https://github\.com/[A-Za-z0-9._/-]+(?:#issuecomment-[0-9]+)?", link)
        and link.startswith(f"https://github.com/{repository}/")
    ):
        return link
    return None


def application(event: dict) -> str | None:
    """Identify a recorded requesting application, without guessing from the account."""
    app = object_value(
        object_value(event.get("comment")).get("performed_via_github_app")
        or event.get("performed_via_github_app")
    )
    return literal(app.get("name")) or literal(app.get("slug"))


def run_link(repository: str, run_id: object) -> str | None:
    """Link the actual native run if its identity is present."""
    if isinstance(run_id, str) and run_id.isdecimal():
        return f"https://github.com/{repository}/actions/runs/{run_id}"
    return None


def command_origin(
    event: dict, event_name: str, command: str, reason: str | None, env: Mapping[str, str]
) -> dict:
    """Capture provenance only after the owner event and command were validated.

    Implements commands-09.
    """
    repository = event["repository"]["full_name"]
    comment = object_value(event.get("comment"))
    link = (
        source_link(repository, comment.get("html_url")) if event_name == "issue_comment" else None
    )
    return {
        "trigger": "issue_comment" if event_name == "issue_comment" else "manual_command",
        "requested_by": literal(event["sender"]["login"]),
        "application": application(event),
        "command": command.strip(),
        "reason": reason,
        "source": link or run_link(repository, env.get("GITHUB_RUN_ID")),
    }


def forwarded_origin(value: object, repository: str) -> dict | None:
    """Read the fixed data contract; do not treat it as an authorization input."""
    if not isinstance(value, dict) or set(value) != set(ORIGIN_FIELDS):
        return None
    if value["trigger"] not in ("issue_comment", "manual_command", "promotion_verification"):
        return None
    result = {key: literal(value[key], allow_tab=key == "command") for key in ORIGIN_FIELDS}
    if result["requested_by"] is None or result["command"] is None:
        return None
    result["source"] = source_link(repository, result["source"])
    return result


def event_data(env: Mapping[str, str]) -> dict:
    """Read the native event file when available."""
    try:
        return object_value(json.loads(Path(env["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8")))
    except (OSError, KeyError, ValueError):
        return {}


def collect_trigger(event: dict, event_name: str, env: Mapping[str, str]) -> dict:
    """Resolve the actual build trigger and distinguish original and retry actors.

    Implements summary-05.
    """
    repository = env.get("GITHUB_REPOSITORY", "")
    actor = literal(env.get("GITHUB_ACTOR"))
    attempt = literal(env.get("GITHUB_RUN_ATTEMPT"))
    run_id = literal(env.get("GITHUB_RUN_ID"))
    inputs = object_value(event.get("inputs"))
    pr = object_value(event.get("pull_request"))
    sender = object_value(event.get("sender"))
    target = None
    if event_name in ("push", "pull_request") or inputs.get("target") == "main":
        target = "MAIN"
    number = (
        pr.get("number") or event.get("number")
        if event_name == "pull_request"
        else inputs.get("pr")
    )
    if re.fullmatch(r"[1-9][0-9]*", str(number)):
        target = f"PR #{number}"
    elif target is None and inputs.get("source_branch") == "dev":
        target = "DEV"
    trigger = {
        "trigger": "unknown",
        "requested_by": None,
        "application": None,
        "command": None,
        "reason": None,
        "source": None,
    }
    if event_name == "workflow_dispatch":
        if actor == "github-actions[bot]":
            try:
                payload = json.loads(
                    env.get("CI_BUILD_ORIGIN") or inputs.get("build_origin") or "{}"
                )
                trigger = forwarded_origin(payload, repository) or trigger
            except (TypeError, ValueError):
                pass
        elif actor is not None:
            trigger.update(
                trigger="manual_workflow",
                requested_by=literal(sender.get("login")) or actor,
                application=application(event),
                reason=literal(env.get("CI_BUILD_REASON") or inputs.get("reason"), 512),
                source=run_link(repository, run_id),
            )
    elif event_name == "push":
        revision = event.get("after")
        link = (
            f"https://github.com/{repository}/commit/{revision}"
            if re.fullmatch(r"[0-9a-f]{40}", str(revision))
            else None
        )
        trigger.update(
            trigger="main_update",
            requested_by=literal(sender.get("login")) or actor,
            application=application(event),
            source=link,
        )
    elif event_name == "pull_request":
        trigger.update(
            trigger="promotion_candidate",
            requested_by=literal(sender.get("login")) or actor,
            application=application(event),
            source=source_link(repository, pr.get("html_url")),
        )
    return {
        **trigger,
        "target": target,
        "workflow_actor": actor,
        "retry_actor": (
            literal(env.get("GITHUB_TRIGGERING_ACTOR")) if attempt not in (None, "1") else None
        ),
        "run_id": run_id,
        "attempt": attempt,
    }


def normalize_trigger(value: object) -> dict | None:
    """Keep only defined trigger fields when reading retained evidence."""
    if not isinstance(value, dict) or not isinstance(value.get("trigger"), str):
        return None
    if value["trigger"] not in TRIGGERS:
        return None
    return {
        key: literal(value.get(key), allow_tab=key == "command")
        for key in (*ORIGIN_FIELDS, *ATTEMPT_FIELDS)
    }


def load_trigger(env: Mapping[str, str]) -> dict | None:
    """Read controller data or native event metadata for older controllers."""
    if not env.get("GITHUB_RUN_ID"):
        return None
    if env.get("CI_BUILD_TRIGGER_FILE"):
        try:
            value = normalize_trigger(
                json.loads(Path(env["CI_BUILD_TRIGGER_FILE"]).read_text(encoding="utf-8"))
            )
            if (
                value is not None
                and value["run_id"] == env.get("GITHUB_RUN_ID")
                and value["attempt"] == env.get("GITHUB_RUN_ATTEMPT")
            ):
                return value
        except (OSError, ValueError):
            pass
    return collect_trigger(event_data(env), env.get("GITHUB_EVENT_NAME", ""), env)


def render_trigger(trigger: dict) -> str:
    """Render the first build report section with safe, explicit values.

    Implements summary-04.
    """
    trigger = normalize_trigger(trigger) or {"trigger": "unknown"}
    kind = trigger.get("trigger")
    reason = trigger.get("reason")
    if reason is None:
        if kind in AUTOMATIC:
            reason = "Not applicable"
        elif kind == "unknown":
            reason = "Unavailable"
        else:
            reason = "Not supplied"
    command = trigger.get("command")
    if command is None and kind in AUTOMATIC | {"manual_workflow"}:
        command = "Not applicable"
    rows = [
        ("Target", trigger.get("target")),
        ("Trigger", TRIGGERS.get(kind, "Unavailable")),
        ("Requested by", trigger.get("requested_by")),
        ("Application", trigger.get("application")),
        ("Workflow actor", trigger.get("workflow_actor")),
        ("Reason", reason),
        ("Command", command),
        ("Source", trigger.get("source")),
        (
            "Run / attempt",
            f"{trigger.get('run_id') or 'Unavailable'} / {trigger.get('attempt') or 'Unavailable'}",
        ),
    ]
    if trigger.get("attempt") not in (None, "1"):
        rows.append(("Retry requested by", trigger.get("retry_actor")))
    return "\n".join(
        [
            "## Build trigger",
            "",
            "| Property | Value |",
            "| --- | --- |",
            *(
                f"| {key} | {escape_cell(value if value is not None else 'Unavailable')} |"
                for key, value in rows
            ),
        ]
    )


def main() -> None:
    """Prepare trigger evidence in the runner temporary directory."""
    output = Path(sys.argv[1])
    trigger = collect_trigger(
        event_data(os.environ), os.getenv("GITHUB_EVENT_NAME", ""), os.environ
    )
    (output / "ci-build-trigger.json").write_text(
        json.dumps(trigger, indent=2) + "\n", encoding="utf-8"
    )
    (output / "ci-build-trigger.md").write_text(render_trigger(trigger) + "\n\n", encoding="utf-8")


if __name__ == "__main__":
    main()
