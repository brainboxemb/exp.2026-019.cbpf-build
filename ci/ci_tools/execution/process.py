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
from collections.abc import Sequence
from pathlib import Path


def run_process(root: Path, command: Sequence[str], log: Path, *, label: str = "setup") -> int:
    """Stream a native command to the console and a retained log."""
    with log.open("w", encoding="utf-8") as output:
        output.write(f"Command: {command!r}\nWorking directory: {root}\n\n")
        output.flush()
        try:
            with subprocess.Popen(
                command,
                cwd=root,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
            ) as process:
                assert process.stdout is not None
                for line in process.stdout:
                    output.write(line)
                    output.flush()
                    print(f"[{label}] {line}", end="", flush=True)
                return process.wait()
        except OSError as exc:
            output.write(f"Process start/execution failed: {exc}\n")
            raise
