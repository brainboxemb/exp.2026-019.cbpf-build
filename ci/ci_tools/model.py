"""Shared build requests, plans and observed results."""

from dataclasses import dataclass
from enum import StrEnum


class Task(StrEnum):
    CI_BUILD = "ci-build"
    CI_UNIT = "ci-unit"
    CI_BDD = "ci-bdd"
    LIBRARY_BUILD = "library-build"
    LIBRARY_TEST = "library-test"
    DOCS_BUILD = "docs-build"


class Scope(StrEnum):
    ALL = "all"
    CI = "ci"
    LIBRARY = "library"
    CHANGED = "changed"
    DOCS = "docs"


class Status(StrEnum):
    PASSED = "passed"
    FAILED = "failed"
    BLOCKED = "blocked"


@dataclass(frozen=True)
class BuildRequest:
    """Explicit scope and repository-relative changed paths."""
    scope: Scope
    changed_paths: tuple[str, ...] = ()


@dataclass(frozen=True)
class BuildPlan:
    """Ordered selection without external commands."""
    tasks: tuple[Task, ...]


@dataclass(frozen=True)
class TaskResult:
    """Actual task outcome and elapsed wall-clock seconds."""
    task: Task
    status: Status
    duration_s: float
    exit_code: int | None = None
    reason: str | None = None


@dataclass(frozen=True)
class BuildResult:
    """Outcomes include failures and dependency-blocked tasks."""
    tasks: tuple[TaskResult, ...]

    @property
    def passed(self) -> bool:
        return all(task.status == Status.PASSED for task in self.tasks)
