"""Injectable external process boundary."""

from pathlib import Path
from typing import Protocol
from cbpf_ci.model import Task


class TaskRunner(Protocol):
    """Run a selected task and return its actual exit code."""
    def run(self, task: Task, log: Path) -> int: ...
