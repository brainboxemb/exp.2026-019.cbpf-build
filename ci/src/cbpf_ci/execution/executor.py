"""Execute an actual plan with a real or mocked process runner."""

from dataclasses import asdict
from time import perf_counter

from cbpf_ci.execution.ports import TaskRunner
from cbpf_ci.model import BuildPlan, BuildResult, Status, TaskResult
from cbpf_ci.planning.policy import DEPENDENCIES
from cbpf_ci.reporting.recorder import RunRecorder


def execute(plan: BuildPlan, runner: TaskRunner, recorder: RunRecorder) -> BuildResult:
    """Attempt independent tasks and block dependent work on failure.

    The initial executor is deliberately sequential. Dependencies not selected
    in the plan are not required for this invocation.
    """
    outcomes = {}
    selected = set(plan.tasks)
    for task in plan.tasks:
        blockers = [dep for dep in DEPENDENCIES[task] if dep in selected
                    and outcomes[dep].status != Status.PASSED]
        if blockers:
            result = TaskResult(task, Status.BLOCKED, 0.0, reason="Blocked by " + ", ".join(blockers))
        else:
            recorder.event("task_started", task=task, log=recorder.task_log(task).name)
            start = perf_counter()
            try:
                code = runner.run(task, recorder.task_log(task))
                result = TaskResult(task, Status.PASSED if code == 0 else Status.FAILED,
                                    perf_counter() - start, code)
            except OSError as exc:
                result = TaskResult(task, Status.FAILED, perf_counter() - start, reason=str(exc))
        outcomes[task] = result
        recorder.event("task_finished", **asdict(result))
    return BuildResult(tuple(outcomes.values()))
