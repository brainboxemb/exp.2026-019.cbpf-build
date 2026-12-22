"""Shared build requests, plans and observed results.

---
kind: implementation
component: model
purpose: "Shared build requests, plans and observed results."
context:
  architecture: ci/docs/architecture.md
---
"""

from dataclasses import dataclass
from enum import StrEnum


class Task(StrEnum):
    """The six supported task identities in this two-package experiment."""

    CI_BUILD = "ci-build"
    CI_UNIT = "ci-unit"
    CI_BDD = "ci-bdd"
    LIBRARY_BUILD = "library-build"
    LIBRARY_TEST = "library-test"
    DOCS_BUILD = "docs-build"


class Scope(StrEnum):
    """Legacy explicit or change-based task selection scope."""

    ALL = "all"
    CI = "ci"
    LIBRARY = "library"
    CHANGED = "changed"
    DOCS = "docs"


class Status(StrEnum):
    """Observed process success, failure or dependency-blocked outcome."""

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
        """True only if every selected task passed; an empty plan is a skip."""
        return all(task.status == Status.PASSED for task in self.tasks)
