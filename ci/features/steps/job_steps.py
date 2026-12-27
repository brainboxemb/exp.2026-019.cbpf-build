"""
---
kind: test_support
component: job
purpose: >-
  Exercise owner commands, shared merge eligibility and job execution using local Git and
  retained reports. Replace external GitHub and Woodpecker calls; do not contact GitHub.
context:
  architecture: ci/docs/architecture/job.md
  requirements: ci/docs/design/job.yml
---
"""

import base64
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from behave import given, then, when

from ci.ci_tools.commands.dispatcher import CommandHandler
from ci.ci_tools.execution.job import execute_job
from ci.ci_tools.reporting.recorder import RunRecorder

REPO = "owner/repo"
HEAD = "a" * 40
MERGED = "b" * 40


def workspace(context):
    """Create an isolated workspace for the scenario."""
    directory = TemporaryDirectory()
    context.add_cleanup(directory.cleanup)
    context.workspace = Path(directory.name)


def git(root, *args):
    """Use a real local Git checkout, without any remote."""
    return subprocess.check_output(["git", "-C", str(root), *args], text=True).strip()


@given("a checkout with a job selecting the workflow {name}")
def job(context, name):
    """Create committed standard job files and two native definitions."""
    workspace(context)
    context.root = context.workspace / "source"
    context.root.mkdir()
    (context.root / ".woodpecker").mkdir()
    for workflow in ("tests", "other", "ci-pytest"):
        (context.root / f".woodpecker/{workflow}.yml").write_text("skip_clone: true\nsteps: []\n")
    (context.root / ".ci").mkdir()
    for target in ("pr", "dev"):
        (context.root / f".ci/{target}.yml").write_text(f"workflows: [{name}]\nparameters: {{}}\n")
    (context.root / "job.pr.yml").write_text("workflows: [other]\nparameters: {}\n")
    git(context.root, "init", "-b", "dev")
    git(context.root, "config", "user.name", "CI scenario")
    git(context.root, "config", "user.email", "test@example.invalid")
    git(context.root, "add", ".")
    git(context.root, "commit", "-m", "Scenario checkout")
    context.revision = git(context.root, "rev-parse", "HEAD")
    context.responses = [{"object": {"sha": context.revision}}]


def execute(context, request_file, revision, *, selection=None, pr=None):
    """Execute the actual job adapter, simulating only the native process."""
    output = context.workspace / "job"
    context.invoked = []

    def native(root, argv, log, *, label):
        assert root == context.root
        assert argv[0:2] == ["woodpecker-cli", "exec"]
        assert f"JOB_OUTPUT={output.as_posix()}" in argv
        definition = Path(argv[-1])
        context.invoked.append(definition.stem)
        context.native_arguments = argv
        markers = output / "reports/workflows"
        markers.mkdir(parents=True)
        (markers / f"{definition.stem}.txt").write_text("started\nexit=0\n")
        return 0

    with patch("ci.ci_tools.execution.job.run_process", side_effect=native):
        context.exit_code = execute_job(
            context.root,
            output,
            request_file=request_file,
            selection=selection,
            expected_revision=revision,
            pr=pr,
        )
    context.job_result = json.loads((output / "job.json").read_text())
    context.manifest = json.loads((output / "manifest.json").read_text())


@when("the job is executed through the native adapter")
def run_job(context):
    """Run the standard PR job on the real fixture revision."""
    execute(context, ".ci/pr.yml", context.revision)


@when("the requested DEV job is executed through the native adapter")
def run_dev(context):
    """Run the standard DEV job using the revision from the accepted request."""
    execute(context, ".ci/dev.yml", context.command_result["result"]["revision"])
    assert context.job_result["request_file"] == ".ci/dev.yml"


@then("only the workflow {name} is invoked and reported")
def selected(context, name):
    """Check actual invocation, successful retained result and manifest producer."""
    assert context.invoked == [name]
    assert context.exit_code == 0
    assert context.job_result["workflows"] == [name]
    assert context.job_result["workflow_results"] == {name: {"exit_code": 0, "paths": []}}
    assert context.job_result["revision"] == context.revision
    assert context.job_result["exit_code"] == 0
    assert context.manifest["producer"] == context.job_result


@then("no workflow is invoked and the retained job reports failure")
def rejected(context):
    """An invalid selection cannot invoke Woodpecker or report success."""
    assert context.invoked == []
    assert context.exit_code != 0
    assert context.job_result["passed"] is False
    assert context.job_result["error"]
    assert context.manifest["producer"] == context.job_result


@given("an open DEV pull request with {freshness} successful build evidence")
def pull_request(context, freshness):
    """Supply native PR and retained evidence responses, current or stale."""
    workspace(context)
    pr = {
        "number": 42,
        "headRefName": "topic",
        "baseRefName": "dev",
        "headRefOid": HEAD,
        "isCrossRepository": False,
        "state": "OPEN",
        "isDraft": False,
        "mergeable": "MERGEABLE",
        "statusCheckRollup": [],
    }
    revision = HEAD if freshness == "current" else MERGED
    record = {
        "repository": REPO,
        "target": "build/pr-42",
        "requested_pr": 42,
        "head_sha": revision,
        "conclusion": "success",
        "build_evidence": "verified",
        "output_evidence": "verified",
        "build": {"revision": revision, "exit_code": 0},
    }
    payload = {"content": base64.b64encode(json.dumps(record).encode()).decode()}
    context.responses = [pr, payload, {"merged": True, "sha": MERGED}]


@when("the owner submits {command}")
def owner_request(context, command):
    """Run the real authorization, parsing, dispatch and command reporting path."""
    actor = {"id": 1, "type": "User", "login": "owner"}
    event = {
        "repository": {"full_name": REPO, "owner": actor},
        "sender": actor,
        "action": "created",
        "comment": {"user": actor, "body": command},
    }
    recorder = RunRecorder(context.workspace / "command")
    # Patch both GitHub API import sites to the same simulated external boundary.
    with (
        patch("ci.ci_tools.application.application.gh_json", side_effect=context.responses) as api,
        patch("ci.ci_tools.repository.merge.operation.gh_json", side_effect=api),
        patch("ci.ci_tools.application.dispatch.subprocess.run") as dispatch,
    ):
        context.command_result = CommandHandler(event, "issue_comment", "1", recorder).run()
    context.api_calls = [call.args for call in api.call_args_list]
    context.dispatched = [call.args[0] for call in dispatch.call_args_list]
    assert json.loads((recorder.output / "command.json").read_text()) == json.loads(
        json.dumps(context.command_result)
    )


@then("the inspected head is squash merged without dispatching a job")
def merged(context):
    """Confirm the guarded external mutation and the reported merge identity."""
    assert context.command_result["status"] == "success"
    result = context.command_result["result"]
    assert result["head_sha"] == HEAD
    assert result["merge_sha"] == MERGED
    writes = [args for args in context.api_calls if "PUT" in args]
    assert len(writes) == 1
    assert "repos/owner/repo/pulls/42/merge" in writes[0]
    assert f"sha={HEAD}" in writes[0]
    assert "merge_method=squash" in writes[0]
    assert context.dispatched == []


@then("the inspected head is reported as eligible without merging or dispatching a job")
def preview(context):
    """Report the inspected merge candidate without making a change."""
    assert context.command_result["status"] == "success"
    result = context.command_result["result"]
    assert result["head_sha"] == HEAD
    assert result["number"] == 42
    assert result["target"] == "dev"
    assert result["method"] == "squash"
    assert "merge_sha" not in result
    assert len(context.api_calls) == 2
    assert not any("PUT" in args for args in context.api_calls)
    assert context.dispatched == []


@then("the command fails without merging or dispatching a job")
def refused(context):
    """Stale evidence cannot result in either an external merge or dispatch."""
    assert context.command_result["status"] == "failed"
    assert context.command_result["error"]
    assert not any("PUT" in args for args in context.api_calls)
    assert context.dispatched == []


@then("the current DEV revision is dispatched using the standard job")
def dev_requested(context):
    """Check the actual dispatch target, revision and standard mode."""
    assert context.command_result["status"] == "success"
    result = context.command_result["result"]
    assert result["state"] == "requested"
    assert result["branch"] == "dev"
    assert result["revision"] == context.revision
    assert result["mode"] == "standard"
    assert len(context.dispatched) == 1
    argv = context.dispatched[0]
    assert argv[:4] == ["gh", "workflow", "run", "ci.yml"]
    assert argv[argv.index("--ref") + 1] == "commands"
    assert "target=job" in argv
    assert "source_branch=dev" in argv
    assert f"expected_revision={context.revision}" in argv
    assert not any("selection=" in token for token in argv)


@given("a committed checkout for an open PR")
def job_pr(context):
    """Provide an actual source checkout and the matching GitHub PR response."""
    job(context, "tests")
    context.responses = [
        {
            "number": 42,
            "state": "open",
            "head": {
                "ref": "topic",
                "sha": context.revision,
                "repo": {"full_name": REPO},
            },
            "base": {"ref": "dev", "repo": {"full_name": REPO}},
        }
    ]


@given("the PR is closed")
def close_pr(context):
    """Simulate a closed native PR before the request."""
    context.responses[0]["state"] = "closed"


@given("the PR head has changed")
def change_pr(context):
    """Simulate a newer PR head than the reviewed local revision."""
    context.responses[0]["head"]["sha"] = HEAD


@when("the owner requests the previous PR revision")
def request_previous(context):
    """Submit the reviewed SHA after the native head changed."""
    owner_request(context, f"/ci job pr 42 {context.revision}")


@when("the requested PR job is executed through the native adapter")
def run_requested_pr(context):
    """Simulate the hosted handoff with the actual dispatched inputs."""
    assert context.command_result["status"] == "success"
    assert len(context.dispatched) == 1
    argv = context.dispatched[0]
    assert argv[:4] == ["gh", "workflow", "run", "ci.yml"]
    assert argv[argv.index("--ref") + 1] == "commands"
    inputs = dict(
        argv[index + 1].split("=", 1) for index, value in enumerate(argv) if value == "-f"
    )
    assert inputs["pr"] == "42"
    assert inputs["source_branch"] == "topic"
    assert inputs["expected_revision"] == context.revision
    context.dispatched_inputs = inputs
    execute(
        context,
        {"job": ".ci/pr.yml", "custom": "job.pr.yml"}.get(inputs["target"]),
        inputs["expected_revision"],
        selection=inputs.get("selection"),
        pr=int(inputs["pr"]),
    )


@then("the PR job uses {mode} and invokes only {workflow}")
def pr_job_result(context, mode, workflow):
    """Verify selected mode, actual execution and retained source/result."""
    result = context.command_result["result"]
    assert result["state"] == "requested"
    assert result["mode"] == mode
    assert result["pr"] == 42
    assert result["revision"] == context.revision
    assert context.dispatched_inputs["target"] == {"standard": "job"}.get(mode, mode)
    selected(context, workflow)
    assert context.job_result["pr"] == 42
    expected_file = {"standard": ".ci/pr.yml", "custom": "job.pr.yml", "selection": None}[mode]
    assert context.job_result["request_file"] == expected_file
    if mode == "selection":
        selector = "ci/tests/test_example.py"
        selection = f"ci-pytest PYTEST_SELECTION={selector}"
        assert context.dispatched_inputs["selection"] == selection
        assert context.job_result["selection"] == selection
        assert context.job_result["parameters"] == {"PYTEST_SELECTION": selector}
        assert f"PYTEST_SELECTION={selector}" in context.native_arguments
    else:
        assert "selection" not in context.dispatched_inputs
        assert context.job_result["parameters"] == {}


@then("the PR job request is refused without dispatch")
def refused_pr_job(context):
    """Refuse invalid PR identity before calling the external workflow."""
    assert context.command_result["status"] == "failed"
    assert context.command_result["error"] == "Expected current same-repository DEV PR head"
    assert context.dispatched == []
