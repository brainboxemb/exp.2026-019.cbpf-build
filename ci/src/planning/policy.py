"""Small explicit project policy, not a generic build configuration language."""

from ci.src.model import Task

CI_TASKS = (Task.CI_BUILD, Task.CI_UNIT, Task.CI_BDD)
LIBRARY_TASKS = (Task.LIBRARY_BUILD, Task.LIBRARY_TEST)

DEPENDENCIES = {
    Task.CI_BUILD: (),
    Task.CI_UNIT: (Task.CI_BUILD,),
    Task.CI_BDD: (Task.CI_BUILD,),
    Task.LIBRARY_BUILD: (Task.CI_UNIT, Task.CI_BDD),
    Task.LIBRARY_TEST: (Task.LIBRARY_BUILD,),
}


def affected_tasks(path: str) -> tuple[Task, ...]:
    """Library changes select library work; infrastructure changes select all.

    Unknown files select all checks. Narrative-only changes skip software.
    """
    if path == "README.md" or path.startswith(("docs/", "ci/docs/")):
        return ()
    if path.startswith(("src/", "tests/")) or path == "pyproject.toml":
        return LIBRARY_TASKS
    return tuple(Task)


def merge_method(source: str, target: str, *, same_repository: bool = True) -> str:
    """Return the required PR merge method or reject an unsupported route."""
    if target == "dev" and source not in ("main", "dev"):
        return "squash"
    if source == "dev" and target == "main" and same_repository:
        return "merge"
    raise ValueError(f"Unsupported merge route: {source} -> {target}")
