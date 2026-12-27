"""
---
kind: tests
component: hosted-publication
purpose: Check the actual hosted workflow configuration and trusted source boundary.
tests: [ci/ci_tools/publication/hosted_publication.py, ci/ci_tools/storage/hosted.py]
context:
  architecture: ci/docs/architecture/publication.md
  requirements: ci/docs/design/hosted-publication.yml
---
"""


def test_publication_listener_has_no_history_schedule():
    """hosted-publication-03, sys05-09, sys05-10, sys05-11, sys05-12: No historical run scan; use the trusted commands ref."""
    from pathlib import Path

    import yaml

    root = Path(__file__).resolve().parents[4]
    workflow = yaml.load(
        (root / ".github/workflows/publication.yml").read_text(), Loader=yaml.BaseLoader
    )
    assert "schedule" not in workflow["on"]
    assert "workflow_run" not in workflow["on"]
    controller = yaml.load((root / ".github/workflows/ci.yml").read_text(), Loader=yaml.BaseLoader)
    assert set(controller["jobs"]) == {"job"}
    job = controller["jobs"]["job"]
    assert job["permissions"]["contents"] == "write"
    assert "github.event.pull_request.head.repo.full_name == github.repository" in job["if"]
    assert "github.head_ref == 'dev'" in job["if"]
    storage = next(step for step in job["steps"] if step.get("name") == "Store build and context")
    assert "always()" in storage["if"]
    assert "refs/heads/commands" in storage["if"]
    assert "steps.identity.outcome == 'success'" in storage["if"]
    assert "--local-source" in storage["run"]
    assert "steps.execute.outcome" in storage["env"]["BUILD_OUTCOME"]
    assert sum(step.get("uses", "").startswith("actions/checkout@") for step in job["steps"]) == 1
    assert not (root / ".github/workflows/storage.yml").exists()
    # sys-22: title is presentation, not a serialization of request identity.
    title = controller["run-name"]
    assert "CI — PR #{0}" in title and "'DEV'" in title and "'MAIN'" in title
    assert "inputs.expected_revision" not in title and "github.sha" not in title
    assert " — custom" in title and "inputs.selection" in title
    request = next(
        step for step in job["steps"] if step.get("name") == "Record validated source request"
    )
    assert "reports/request.json" in request["run"]
    assert "controller_sha" in request["run"] and "requested_pr" in request["run"]
    listener = yaml.load(
        (root / ".github/workflows/commands.yml").read_text(), Loader=yaml.BaseLoader
    )
    assert "github.event.comment.body" in listener["run-name"]
    assert "github.actor_id" in listener["run-name"]
    assert workflow["on"]["workflow_dispatch"]["inputs"]["operation"]["options"] == [
        "publish",
        "redeploy",
    ]
    checkout = next(
        step
        for step in workflow["jobs"]["storage"]["steps"]
        if step.get("uses", "").startswith("actions/checkout@")
    )
    assert checkout["with"]["ref"] == "refs/heads/commands"
