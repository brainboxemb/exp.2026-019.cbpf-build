"""Pure task selection without external processes.

---
kind: implementation
component: planner
purpose: "Pure task selection without external processes."
context:
  architecture: ci/docs/architecture/execution.md
---
"""

from ..model import BuildPlan, BuildRequest, Scope, Task
from ..planning.policy import CI_TASKS, DOCS_TASKS, LIBRARY_TASKS, affected_tasks


def plan(request: BuildRequest) -> BuildPlan:
    """Select tasks in dependency order, without duplicates."""
    if request.scope == Scope.ALL:
        return BuildPlan(tuple(Task))
    if request.scope == Scope.CI:
        return BuildPlan(CI_TASKS)
    if request.scope == Scope.LIBRARY:
        return BuildPlan(LIBRARY_TASKS)
    if request.scope == Scope.DOCS:
        return BuildPlan(DOCS_TASKS)
    selected = {task for path in request.changed_paths for task in affected_tasks(path)}
    return BuildPlan(tuple(task for task in Task if task in selected))
