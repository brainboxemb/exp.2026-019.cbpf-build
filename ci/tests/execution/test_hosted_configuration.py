"""
---
kind: tests
component: hosted-configuration
purpose: Verify checked-in GitHub trigger, command trust and artifact retention settings.
context:
  architecture: ci/docs/architecture/execution.md
---
"""

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]


def read_yaml(path):
    """Read workflow YAML without treating the on key as a boolean."""
    return yaml.load((ROOT / path).read_text(encoding="utf-8"), Loader=yaml.BaseLoader)


def test_command_listener_uses_fixed_active_ref():
    """commands-01: Receive owner commands on MAIN and check out only the active commands ref."""
    workflow = read_yaml(".github/workflows/commands.yml")
    assert set(workflow["on"]) == {"issue_comment", "workflow_dispatch"}
    assert workflow["on"]["issue_comment"]["types"] == ["created"]
    job = workflow["jobs"]["command"]
    assert "github.ref == 'refs/heads/main'" in job["if"]
    assert "github.event.repository.owner.id" in job["if"]
    checkouts = [
        step for step in job["steps"] if step.get("uses", "").startswith("actions/checkout@")
    ]
    assert len(checkouts) == 1
    assert checkouts[0]["with"]["ref"] == "refs/heads/commands"
    handler = next(
        step for step in job["steps"] if step.get("name") == "Execute authenticated command"
    )
    assert handler["run"] == "python -m ci remote"


def test_automatic_main_trigger_configuration():
    """sys01-10, sys01-11, sys01-12: Configure automatic verification only for MAIN and DEV-to-MAIN."""
    workflow = read_yaml(".github/workflows/ci.yml")
    assert workflow["on"]["push"]["branches"] == ["main"]
    assert workflow["on"]["pull_request"]["branches"] == ["main"]
    job = workflow["jobs"]["job"]
    assert "github.head_ref == 'dev'" in job["if"]
    assert "github.event.pull_request.head.repo.full_name == github.repository" in job["if"]
    assert (
        "github.event_name != 'workflow_dispatch' || inputs.target == 'main'"
        in job["env"]["JOB_REQUEST"]
    )
    assert "'.ci/main.yml'" in job["env"]["JOB_REQUEST"]


def test_retention_configuration():
    """sys06-10: Configure 30-day retention for every independent build artifact group."""
    action = read_yaml(".github/actions/retain-results/action.yml")
    uploads = [
        step
        for step in action["runs"]["steps"]
        if step.get("uses", "").startswith("actions/upload-artifact@")
    ]
    assert len(uploads) == 5
    assert all(step["with"]["retention-days"] == "30" for step in uploads)
