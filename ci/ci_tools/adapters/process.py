"""Real subprocess adapter, streaming stdout and stderr to console and disk.

---
kind: implementation
component: process
purpose: "Real subprocess adapter, streaming stdout and stderr to console and disk."
context:
  architecture: ci/docs/architecture/execution.md
---
"""

import subprocess
from collections.abc import Mapping, Sequence
from pathlib import Path

from ..model import Task


class SubprocessRunner:
    """Execute explicit argument vectors in the consuming repository."""

    def __init__(self, root: Path, commands: Mapping[Task, Sequence[str]]) -> None:
        """Bind immutable argument vectors to a consuming checkout."""
        self.root = root
        self.commands = {task: tuple(argv) for task, argv in commands.items()}

    def run(self, task: Task, log: Path) -> int:
        """Preserve both output streams and the original exit code."""
        return run_process(self.root, self.commands[task], log, label=task.value)


def run_process(root: Path, command: Sequence[str], log: Path, *, label: str = "setup") -> int:
    """Stream a native command to the console and a retained log."""
    with log.open("w", encoding="utf-8") as output:
        output.write(f"Command: {command!r}\nWorking directory: {root}\n\n")
        output.flush()
        try:
            with subprocess.Popen(command, cwd=root, stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                                  errors="replace", bufsize=1) as process:
                assert process.stdout is not None
                for line in process.stdout:
                    output.write(line)
                    output.flush()
                    print(f"[{label}] {line}", end="", flush=True)
                return process.wait()
        except OSError as exc:
            output.write(f"Process start/execution failed: {exc}\n")
            raise
