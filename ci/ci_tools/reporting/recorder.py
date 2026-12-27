"""
---
kind: implementation
component: recorder
purpose: "Create a new run directory and append timestamped events to logs/events.jsonl."
context:
  architecture: ci/docs/architecture/execution.md
  requirements: ci/docs/design/recorder.yml
---
"""

import json
import logging
from datetime import UTC, datetime
from pathlib import Path
from threading import Lock

LOGGER = logging.getLogger("ci")


class RunRecorder:
    """Create the output directory and JSON event log for one CI run.

    Implements recorder-01.

    The output directory must be new, so an invocation cannot replace earlier
    evidence. Events are appended to logs/events.jsonl and emitted to the CI
    logger under a process-local lock. The recorder does not decide test success
    or publish the directory.

    Attributes:
        output: Path to the current invocation's evidence directory.
    """

    def __init__(self, output: Path) -> None:
        """Create the new output directory and its logs subdirectory.

        Args:
            output: Path that must not already exist.

        Raises:
            FileExistsError: The output directory already exists.
            OSError: The filesystem cannot create the required directories.
        """
        self.output = output
        self._event_lock = Lock()
        self.output.mkdir(parents=True, exist_ok=False)
        (self.output / "logs").mkdir()

    def event(self, event_name: str, **fields: object) -> None:
        """Append one JSON event to logs/events.jsonl and log the same event.

        Args:
            event_name: Event identifier.
            **fields: Additional JSON-serializable event data.

        Raises:
            ValueError: A field would override the reserved event identity or timestamp.
            TypeError: A field cannot be serialized as JSON.
            OSError: The event log cannot be opened or written.

        Each record includes a UTC timestamp and event name owned by the recorder.
        The lock serializes writes within this recorder instance; it is not a
        cross-process locking protocol.
        """
        if "time" in fields or "event" in fields:
            raise ValueError("Reserved event field")
        with self._event_lock:
            record = {"time": datetime.now(UTC).isoformat(), "event": event_name, **fields}
            with (self.output / "logs/events.jsonl").open("a", encoding="utf-8") as file:
                file.write(json.dumps(record) + "\n")
            LOGGER.info("%s %s", event_name, fields)
