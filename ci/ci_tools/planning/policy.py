"""Small explicit project policy, not a generic build configuration language.

---
kind: implementation
component: policy
purpose: "Small explicit project policy, not a generic build configuration language."
context:
  architecture: ci/docs/architecture/execution.md
---
"""

from ..model import Task

CI_TASKS = (Task.CI_BUILD, Task.CI_UNIT, Task.CI_BDD)
LIBRARY_TASKS = (Task.LIBRARY_BUILD, Task.LIBRARY_TEST)
DOCS_TASKS = (Task.DOCS_BUILD,)

DEPENDENCIES = {
    Task.CI_BUILD: (),
    Task.CI_UNIT: (Task.CI_BUILD,),
    Task.CI_BDD: (Task.CI_BUILD,),
    Task.LIBRARY_BUILD: (Task.CI_UNIT, Task.CI_BDD),
    Task.LIBRARY_TEST: (Task.LIBRARY_BUILD,),
    Task.DOCS_BUILD: (Task.CI_UNIT, Task.CI_BDD, Task.LIBRARY_TEST),
}


def affected_tasks(path: str) -> tuple[Task, ...]:
    """Select software and documentation affected by a repository path.

    A source change also affects the generated Python reference. Documentation
    sources and configuration need only the documentation task. Files outside
    the site (repository README files) do not trigger a build.
    """
    if path.startswith("ci/docs/") or path in ("ci/mkdocs.yml", "ci/requirements-docs.txt"):
        return DOCS_TASKS
    if path.startswith("docs/") or path in ("README.md", "ci/README.md"):
        return ()
    if path.startswith("src/") or path == "pyproject.toml":
        return LIBRARY_TASKS + DOCS_TASKS
    if path.startswith("tests/"):
        return LIBRARY_TASKS
    return tuple(Task)


def merge_method(source: str, target: str, *, same_repository: bool = True) -> str:
    """Return the required PR merge method or reject an unsupported route."""
    if target == "dev" and source not in ("main", "dev"):
        return "squash"
    if source == "dev" and target == "main" and same_repository:
        return "merge"
    raise ValueError(f"Unsupported merge route: {source} -> {target}")
