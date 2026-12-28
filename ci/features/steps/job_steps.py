"""
---
kind: test_support
component: job
purpose: Run direct job and PR refusal scenarios through the shared mock CI environment.
context:
  architecture: ci/docs/architecture/job.md
  requirements: ci/docs/design/job.yml
---
"""

import json
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory

from behave import given, then, when

from ci.tests.support.mock_ci import mock_ci_environment


def workspace(context, *, workflow="ci-pytest"):
    """Use the same temporary repository and external simulation as pytest."""
    stack = ExitStack()
    context.add_cleanup(stack.close)
    root = Path(stack.enter_context(TemporaryDirectory()))
    context.ci = stack.enter_context(mock_ci_environment(root, pr_workflow=workflow))


@given("a checkout with a job selecting the workflow {name}")
def job(context, name):
    """Create the requested standard PR job in a committed local checkout."""
    workspace(context, workflow=name)
    context.workflow = name


@when("the job is executed through the native adapter")
def run_job(context):
    """Run the local CLI with the fixture's committed revision."""
    exit_code = 1 if context.workflow == "missing" else 0
    output = context.ci.build(branch="topic", pr=42, request=".ci/pr.yml", expected_exit=exit_code)
    context.job_result = json.loads((output / "job.json").read_text())
    context.manifest = json.loads((output / "manifest.json").read_text())


@then("only the workflow {name} is invoked and reported")
def selected(context, name):
    """Check selected workflow, successful result and retained manifest."""
    assert len(context.ci.native_calls) == 1
    assert Path(context.ci.native_calls[0][-1]).stem == name
    assert context.job_result["workflows"] == [name]
    assert context.job_result["workflow_results"] == {
        name: {"exit_code": 0, "paths": ["tests/ci-unit.xml"]}
    }
    assert context.job_result["revision"] == context.ci.revision
    assert context.job_result["exit_code"] == 0
    assert context.job_result["test_suites"] == {
        "ci-unit": {"passed": 1, "failed": 0, "errors": 0, "skipped": 0}
    }
    assert context.manifest["producer"] == context.job_result


@then("no workflow is invoked and the retained job reports failure")
def rejected(context):
    """An invalid workflow cannot invoke Woodpecker or report success."""
    assert not context.ci.native_calls
    assert context.job_result["passed"] is False
    assert context.job_result["error"]
    assert context.manifest["producer"] == context.job_result


@given("a committed checkout for an open PR")
def job_pr(context):
    """Create a local checkout and a simulated GitHub PR at its current revision."""
    workspace(context)
    repo = context.ci.repository
    context.pr = {
        "number": 42,
        "state": "open",
        "head": {
            "ref": "topic",
            "sha": context.ci.revision,
            "repo": {"full_name": repo},
        },
        "base": {"ref": "dev", "repo": {"full_name": repo}},
    }


@given("the PR is closed")
def close_pr(context):
    """Simulate a closed PR before the request."""
    context.pr["state"] = "closed"


@given("the PR head has changed")
def change_pr(context):
    """Simulate a newer PR head than the reviewed local revision."""
    context.pr["head"]["sha"] = "a" * 40


@when("the owner submits {command}")
def owner_request(context, command):
    """Submit the owner command through the real remote CLI."""
    context.ci.expect_gh("api", f"repos/{context.ci.repository}/pulls/42", response=context.pr)
    context.command_result = context.ci.submit(command, status="failed")


@when("the owner requests the previous PR revision")
def request_previous(context):
    """Submit the reviewed SHA after the native head changed."""
    owner_request(context, f"/ci job pr 42 {context.ci.revision}")


@then("the PR job request is refused without dispatch")
def refused_pr_job(context):
    """Refuse invalid PR identity before calling the external workflow."""
    assert context.command_result["status"] == "failed"
    assert context.command_result["error"] == "Expected current same-repository DEV PR head"
    assert not any(call[:2] == ("workflow", "run") for call in context.ci.gh_calls)
    assert not context.ci.native_calls
