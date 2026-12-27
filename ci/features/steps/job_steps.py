"""
---
kind: test_support
component: job
purpose: >-
  Exercise direct job execution and rejected PR job requests using local Git.
  Replace external GitHub and Woodpecker calls; do not contact GitHub.
context:
  architecture: ci/docs/architecture/job.md
  requirements: ci/docs/design/job.yml
---
"""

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
    # Supply the PR response and reject any dispatch in the refusal scenarios.
    with (
        patch("ci.ci_tools.application.application.gh_json", side_effect=context.responses),
        patch("ci.ci_tools.application.dispatch.subprocess.run") as dispatch,
    ):
        context.command_result = CommandHandler(event, "issue_comment", "1", recorder).run()
    context.dispatched = [call.args[0] for call in dispatch.call_args_list]
    assert json.loads((recorder.output / "command.json").read_text()) == json.loads(
        json.dumps(context.command_result)
    )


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


@then("the PR job request is refused without dispatch")
def refused_pr_job(context):
    """Refuse invalid PR identity before calling the external workflow."""
    assert context.command_result["status"] == "failed"
    assert context.command_result["error"] == "Expected current same-repository DEV PR head"
    assert context.dispatched == []
