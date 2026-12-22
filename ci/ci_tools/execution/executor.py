"""Execute selected tasks with a real or mocked process runner.

---
kind: implementation
component: executor
purpose: "Execute selected tasks with a real or mocked process runner."
context:
  architecture: ci/docs/architecture/execution.md
  requirements: ci/docs/requirements/executor.yml
---
"""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from time import perf_counter

from .ports import TaskRunner
from ..model import BuildPlan, BuildResult, Status, Task, TaskResult
from ..planning.policy import DEPENDENCIES
from ..reporting.recorder import RunRecorder


def _run_task(task: Task, runner: TaskRunner, recorder: RunRecorder) -> TaskResult:
    """Record actual start and finish around one external task."""
    recorder.event("task_started", task=task, log=recorder.task_log(task).name)
    start = perf_counter()
    try:
        code = runner.run(task, recorder.task_log(task))
        result = TaskResult(task, Status.PASSED if code == 0 else Status.FAILED,
                            perf_counter() - start, code)
    except OSError as exc:
        result = TaskResult(task, Status.FAILED, perf_counter() - start, reason=str(exc))
    recorder.event("task_finished", **asdict(result))
    return result


def execute(plan: BuildPlan, runner: TaskRunner, recorder: RunRecorder,
            *, workers: int = 1) -> BuildResult:
    """Run independent tasks concurrently within dependency-ready groups.

    Dependencies outside the selected plan are not required for this run.
    Failure blocks dependent tasks, not independent ones. Results retain plan
    order, while events record actual execution order. The small fixed graph
    needs no separate scheduler service.

    Implements executor-01.
    """
    if workers < 1:
        raise ValueError("workers must be positive")
    selected = set(plan.tasks)
    pending = list(plan.tasks)
    outcomes = {}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        while pending:
            ready = [task for task in pending
                     if all(dep not in selected or dep in outcomes
                            for dep in DEPENDENCIES[task])]
            if not ready:
                raise ValueError("Build plan contains unresolved dependencies")
            futures = {}
            for task in ready:
                blockers = [dep for dep in DEPENDENCIES[task] if dep in selected
                            and outcomes[dep].status != Status.PASSED]
                if blockers:
                    result = TaskResult(task, Status.BLOCKED, 0.0,
                                        reason="Blocked by " + ", ".join(blockers))
                    outcomes[task] = result
                    recorder.event("task_finished", **asdict(result))
                else:
                    futures[task] = pool.submit(_run_task, task, runner, recorder)
                pending.remove(task)
            for task, future in futures.items():
                outcomes[task] = future.result()
    return BuildResult(tuple(outcomes[task] for task in plan.tasks))
