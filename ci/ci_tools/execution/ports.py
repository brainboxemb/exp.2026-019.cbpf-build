"""Injectable external process boundary.

---
kind: implementation
component: ports
purpose: "Injectable external process boundary."
context:
  architecture: ci/docs/architecture/execution.md
---
"""

from pathlib import Path
from typing import Protocol
from ..model import Task


class TaskRunner(Protocol):
    """Run a selected task and return its actual exit code."""
    def run(self, task: Task, log: Path) -> int:
        """Execute one selected task, retain its log and return the native exit code."""
        ...
