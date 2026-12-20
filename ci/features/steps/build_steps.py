"""Drive the real planner/executor with a small process stub."""

from pathlib import Path
from tempfile import TemporaryDirectory

from behave import given, when, then

from cbpf_ci.execution.executor import execute
from cbpf_ci.model import BuildRequest, Scope, Status, Task
from cbpf_ci.planning.planner import plan
from cbpf_ci.reporting.recorder import RunRecorder


class ProcessStub:
    def __init__(self, failed):
        self.failed = failed
        self.calls = []

    def run(self, task, log):
        self.calls.append(task)
        log.write_text(f"stub {task}\n", encoding="utf-8")
        return int(task in self.failed)


@given("the build scope is {scope}")
def scope(context, scope):
    context.request = BuildRequest(Scope(scope))


@given("the changed path is {path}")
def changed(context, path):
    context.request = BuildRequest(Scope.CHANGED, (path,))


@given("{task} will fail")
def fail(context, task):
    context.failed = {Task(task)}


@when("the build is executed")
def run(context):
    context.runner = ProcessStub(getattr(context, "failed", set()))
    with TemporaryDirectory() as directory:
        context.result = execute(plan(context.request), context.runner,
                                 RunRecorder(Path(directory) / "run"))


@then("the executed tasks are {tasks}")
def calls(context, tasks):
    assert context.runner.calls == [Task(t.strip()) for t in tasks.split(",")]


@then("no tasks are executed")
def no_calls(context):
    assert context.runner.calls == []


@then("the build passes")
def passed(context):
    assert context.result.passed


@then("the build fails")
def failed(context):
    assert not context.result.passed


@then("{tasks} are blocked")
def blocked(context, tasks):
    assert [r.task for r in context.result.tasks if r.status == Status.BLOCKED] == [
        Task(t.strip()) for t in tasks.split(",")
    ]
