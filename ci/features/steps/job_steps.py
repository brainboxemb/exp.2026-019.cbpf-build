"""Exercise explicit job and command request behavior.

---
kind: test_support
component: job
purpose: "Resolve native job selection and parse explicit repository requests."
context:
  architecture: ci/docs/architecture/job.md
  requirements: ci/docs/requirements/job.yml
---
"""

from pathlib import Path
from tempfile import TemporaryDirectory

from behave import given, when, then

from ci.ci_tools.execution.job import load_job
from ci.ci_tools.commands.request import parse


@given("a job selecting the workflow {name}")
def job(context, name):
    """Prepare a job and one available native workflow."""
    directory = TemporaryDirectory()
    context.add_cleanup(directory.cleanup)
    context.root = Path(directory.name)
    (context.root / ".woodpecker").mkdir()
    (context.root / ".woodpecker/tests.yml").write_text("skip_clone: true\nsteps: []\n")
    (context.root / "ci/jobs").mkdir(parents=True)
    (context.root / "ci/jobs/pr.yml").write_text(f"workflows: [{name}]\nparameters: {{}}\n")


@when("the request is resolved")
def resolve(context):
    """Use the production request reader."""
    try:
        context.paths, _ = load_job(context.root)
    except ValueError as exc:
        context.error = exc


@then("only the workflow {name} is selected")
def selected(context, name):
    """Check that the request selects exactly one definition."""
    assert [path.stem for path in context.paths] == [name]


@then("the request is rejected")
def rejected(context):
    """Check that validation refuses the request."""
    assert isinstance(context.error, ValueError)


@given("the owner requests {command}")
def owner_request(context, command):
    """Use a concrete command line."""
    context.command = command


@when("the command is parsed")
def parse_command(context):
    """Parse through the production command interface."""
    context.request = parse(context.command)


@then("the command action is {action}")
def action(context, action):
    """Verify that merge and job operations remain independent."""
    assert context.request.action == action
