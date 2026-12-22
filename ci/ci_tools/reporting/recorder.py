"""Persist structured events, individual process logs and a final summary.

---
kind: implementation
component: recorder
purpose: "Persist structured events, individual process logs and a final summary."
context:
  architecture: ci/docs/architecture/execution.md
  requirements: ci/docs/requirements/recorder.yml
---
"""

import json
import logging
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock

from ..model import BuildPlan, BuildRequest, BuildResult, Task
from .artifacts import wheel_manifest

LOGGER = logging.getLogger("ci")


class RunRecorder:
    """Own a separate output directory for each invocation."""

    def __init__(self, output: Path) -> None:
        """Create a fresh run directory; never overwrite retained evidence."""
        self.output = output
        self._event_lock = Lock()
        self.output.mkdir(parents=True, exist_ok=False)
        (self.output / 'logs').mkdir()

    def event(self, event_name: str, **fields: object) -> None:
        """Append a UTC timestamped event immediately."""
        with self._event_lock:
            record = {"time": datetime.now(timezone.utc).isoformat(), "event": event_name, **fields}
            with (self.output / "logs/events.jsonl").open("a", encoding="utf-8") as file:
                file.write(json.dumps(record) + "\n")
            LOGGER.info("%s %s", event_name, fields)

    def task_log(self, task: Task) -> Path:
        """Return the unique process log path for one selected task."""
        return self.output / "logs" / f"{task.value}.log"

    def finish(
        self, request: BuildRequest, plan: BuildPlan, result: BuildResult,
        planning_s: float, execution_s: float, total_s: float,
        metadata: dict[str, str], *, setup_s: float = 0.0,
    ) -> None:
        """Write a machine-readable run summary after resolving tasks."""
        data = {
            "metadata": metadata, "request": asdict(request), "plan": asdict(plan),
            "passed": result.passed,
            "timing_s": {"planning": planning_s, "setup": setup_s, "execution": execution_s, "total": total_s},
            "results": [asdict(task) for task in result.tasks],
            "wheels": wheel_manifest(self.output),
        }
        (self.output / "run.json").write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        self.event("run_finished", passed=result.passed, duration_s=total_s)
