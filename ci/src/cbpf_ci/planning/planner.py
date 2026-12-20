"""Pure task selection without external processes."""

from cbpf_ci.model import BuildPlan, BuildRequest, Scope, Task
from cbpf_ci.planning.policy import CI_TASKS, LIBRARY_TASKS, affected_tasks


def plan(request: BuildRequest) -> BuildPlan:
    """Select tasks in dependency order, without duplicates."""
    if request.scope == Scope.ALL:
        return BuildPlan(tuple(Task))
    if request.scope == Scope.CI:
        return BuildPlan(CI_TASKS)
    if request.scope == Scope.LIBRARY:
        return BuildPlan(LIBRARY_TASKS)
    selected = {task for path in request.changed_paths for task in affected_tasks(path)}
    return BuildPlan(tuple(task for task in Task if task in selected))
