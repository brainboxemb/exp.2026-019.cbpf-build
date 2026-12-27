"""
---
kind: tests
component: build-trigger
purpose: Verify native and forwarded build trigger provenance independently of GitHub writes.
context:
  architecture: ci/docs/architecture/execution.md
  requirements: ci/docs/design/summary.yml
tests: [ci/ci_tools/reporting/build_trigger.py]
---
"""

# Supply example GitHub events and forwarded request data to the trigger reader.
# Check the reported original requester, reason and source across retries and
# automatic runs, including missing or forged metadata. No GitHub calls are made.

import json

import pytest

from ci.ci_tools.reporting.build_trigger import collect_trigger, render_trigger

REPO = "owner/repo"
SOURCE = f"https://github.com/{REPO}/issues/63#issuecomment-42"


def environment(actor="owner", attempt="1"):
    """Provide native GitHub attempt identity."""
    return {
        "GITHUB_REPOSITORY": REPO,
        "GITHUB_ACTOR": actor,
        "GITHUB_RUN_ID": "42",
        "GITHUB_RUN_ATTEMPT": attempt,
        "GITHUB_TRIGGERING_ACTOR": "retry-owner",
    }


def origin(reason=None, trigger="issue_comment"):
    """Represent the original authorized request."""
    return {
        "trigger": trigger,
        "requested_by": "owner",
        "application": "ChatGPT Codex Connector",
        "command": "/ci job dev",
        "reason": reason,
        "source": SOURCE,
    }


@pytest.mark.parametrize(
    "inputs,target",
    [
        ({"source_branch": "dev"}, "DEV"),
        ({"source_branch": "topic", "pr": "5"}, "PR #5"),
        ({"target": "main"}, "MAIN"),
    ],
)
def test_delegated_request_and_retry(inputs, target):
    """summary-04, summary-05, sys05-16, sys05-18: Preserve the requester independently of retry and bot actors.

    Scenario:
    - Forward an owner-issued /ci job dev request with reason Verify | <example>, application and
      source URL. Parameterize DEV, PR #5 and MAIN targets.
    - Read native attempts 1 and 2 as github-actions[bot].
    - Expect original request fields to match both attempts; only retry attempt 2 names
      retry-owner. Expect the reason escaped for Markdown and the retry actor displayed.
    """
    original = origin("Verify | <example>")
    event = {"inputs": {**inputs, "build_origin": json.dumps(original)}}
    first = collect_trigger(event, "workflow_dispatch", environment("github-actions[bot]"))
    retry = collect_trigger(event, "workflow_dispatch", environment("github-actions[bot]", "2"))
    assert first["target"] == retry["target"] == target
    for key, value in original.items():
        assert first[key] == retry[key] == value
    assert first["workflow_actor"] == retry["workflow_actor"] == "github-actions[bot]"
    assert first["retry_actor"] is None
    assert retry["retry_actor"] == "retry-owner"
    assert retry["attempt"] == "2"
    assert "| Reason | Verify &#124; &lt;example&gt; |" in render_trigger(retry)
    assert "| Retry requested by | retry-owner |" in render_trigger(retry)


def test_direct_manual_request_ignores_forged_forwarded_metadata():
    """sys05-17: Use the native manual actor, not a user-supplied forwarded identity.

    Scenario:
    - Supply a manual workflow event from owner with target main and a forwarded
      requested_by=someone-else.
    - Read the trigger with native actor owner.
    - Expect manual_workflow, owner, the manual reason and run 42 URL; the command is Not
      applicable.
    """
    event = {
        "sender": {"login": "owner"},
        "inputs": {
            "target": "main",
            "build_origin": json.dumps({**origin(), "requested_by": "someone-else"}),
            "reason": "Manual verification",
        },
    }
    trigger = collect_trigger(event, "workflow_dispatch", environment())
    assert trigger["trigger"] == "manual_workflow"
    assert trigger["requested_by"] == "owner"
    assert trigger["reason"] == "Manual verification"
    assert trigger["source"] == f"https://github.com/{REPO}/actions/runs/42"
    assert "| Command | Not applicable |" in render_trigger(trigger)


@pytest.mark.parametrize(
    "event_name,event,kind,target",
    [
        (
            "push",
            {"after": "a" * 40, "sender": {"login": "owner"}},
            "main_update",
            "MAIN",
        ),
        (
            "pull_request",
            {"pull_request": {"number": 7, "html_url": f"https://github.com/{REPO}/pull/7"}},
            "promotion_candidate",
            "PR #7",
        ),
        (
            "workflow_dispatch",
            {
                "inputs": {
                    "target": "main",
                    "build_origin": json.dumps(origin(trigger="promotion_verification")),
                }
            },
            "promotion_verification",
            "MAIN",
        ),
    ],
)
def test_automatic_triggers(event_name, event, kind, target):
    """sys05-17, sys05-20: Identify automatic events without inventing a reason.

    Scenario:
    - Supply a MAIN push, PR #7 promotion candidate or forwarded promotion_verification request.
    - Read the native trigger for each case.
    - Expect the corresponding trigger kind and target, a source link and Reason=Not applicable in
      the report.
    """
    actor = "github-actions[bot]" if event_name == "workflow_dispatch" else "owner"
    trigger = collect_trigger(event, event_name, environment(actor))
    assert trigger["trigger"] == kind
    assert trigger["target"] == target
    assert trigger["source"] is not None
    assert "| Reason | Not applicable |" in render_trigger(trigger)


def test_missing_origin_is_not_attributed_to_bot():
    """sys05-19: Missing forwarded provenance remains explicitly unavailable.

    Scenario:
    - Supply a DEV workflow dispatch by github-actions[bot] without build_origin.
    - Collect and render its trigger.
    - Expect target DEV, requested_by=None, unknown trigger and Requested by/Reason=Unavailable.
    """
    trigger = collect_trigger(
        {"inputs": {"source_branch": "dev"}},
        "workflow_dispatch",
        environment("github-actions[bot]"),
    )
    assert trigger["target"] == "DEV"
    assert trigger["requested_by"] is None
    assert trigger["trigger"] == "unknown"
    assert "| Requested by | Unavailable |" in render_trigger(trigger)
    assert "| Reason | Unavailable |" in render_trigger(trigger)


def test_explicit_request_without_reason():
    """sys05-20: A valid explicit request without a reason is not an automatic event.

    Scenario:
    - Supply a valid owner issue-comment origin for a DEV dispatch, with reason=None.
    - Render the collected trigger.
    - Expect Reason=Not supplied and Trigger=Issue comment, rather than treating it as automatic.
    """
    trigger = collect_trigger(
        {"inputs": {"source_branch": "dev", "build_origin": json.dumps(origin())}},
        "workflow_dispatch",
        environment("github-actions[bot]"),
    )
    assert "| Reason | Not supplied |" in render_trigger(trigger)
    assert "| Trigger | Issue comment |" in render_trigger(trigger)
