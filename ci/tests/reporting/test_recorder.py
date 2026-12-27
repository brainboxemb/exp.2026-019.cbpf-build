"""
---
kind: tests
component: recorder
purpose: Verify fresh invocation directories and persistent timestamped events.
tests: [ci/ci_tools/reporting/recorder.py]
context:
  architecture: ci/docs/architecture/execution.md
  requirements: ci/docs/design/recorder.yml
---
"""

# Record events in a temporary invocation directory and read the actual JSON lines.
# Check timestamps, append-only evidence and refusal to overwrite an existing run
# or replace reserved event fields.

import json
from datetime import datetime, timedelta

import pytest

from ci.ci_tools.reporting.recorder import RunRecorder


def test_recorder_preserves_original_event_stream(tmp_path):
    """recorder-01: Append timestamped events and refuse an existing invocation directory.

    Scenario:
    - Create a temporary run and record started with revision a repeated 40 times.
    - Append finished with exit code 7. Expect the original bytes to be unchanged at the start of
      the log, both events in order, and UTC timestamps.
    - Try creating a second RunRecorder at the same path. Expect FileExistsError and an unchanged
      log.
    """
    output = tmp_path / "run"
    recorder = RunRecorder(output)
    recorder.event("started", revision="a" * 40)
    path = output / "logs/events.jsonl"
    original = path.read_bytes()
    recorder.event("finished", exit_code=7)
    combined = path.read_bytes()
    assert combined.startswith(original)
    events = [json.loads(line) for line in combined.splitlines()]
    assert [event["event"] for event in events] == ["started", "finished"]
    assert events[0]["revision"] == "a" * 40
    assert events[1]["exit_code"] == 7
    for event in events:
        assert datetime.fromisoformat(event["time"]).utcoffset() == timedelta(0)
    with pytest.raises(FileExistsError):
        RunRecorder(output)
    assert path.read_bytes() == combined


@pytest.mark.parametrize("field", ["time", "event"])
def test_recorder_refuses_reserved_fields(tmp_path, field):
    """recorder-01: Keep the recorded event identifier and timestamp authoritative.

    Scenario:
    - Record started and save the original event log.
    - Try recording finished while supplying time or event as an extra field.
    - Expect ValueError identifying the reserved field and no change to the file.
    """
    recorder = RunRecorder(tmp_path / "run")
    recorder.event("started")
    path = recorder.output / "logs/events.jsonl"
    before = path.read_bytes()
    with pytest.raises(ValueError, match="Reserved event field"):
        recorder.event("finished", **{field: "override"})
    assert path.read_bytes() == before
