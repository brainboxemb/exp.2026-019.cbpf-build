"""Verify selected task execution, failure propagation and concurrency.

---
kind: tests
component: executor
purpose: "Verify selected task execution, failure propagation and concurrency."
context:
  architecture: ci/docs/architecture/execution.md
  requirements: ci/docs/requirements/executor.yml
---
"""

import json
import sys
from unittest.mock import Mock, call

from ci.ci_tools.adapters.process import SubprocessRunner
from ci.ci_tools.execution.executor import execute
from ci.ci_tools.execution.ports import TaskRunner
from ci.ci_tools.model import BuildPlan, BuildRequest, Scope, Status, Task
from ci.ci_tools.reporting.recorder import RunRecorder


def test_failed_infrastructure_blocks_library(tmp_path):
    runner = Mock(spec=TaskRunner)
    runner.run.side_effect = [0, 1, 0]
    recorder = RunRecorder(tmp_path / "run")
    selected = BuildPlan(tuple(Task))
    result = execute(selected, runner, recorder)
    assert not result.passed
    assert [r.status for r in result.tasks] == [
        Status.PASSED, Status.FAILED, Status.PASSED, Status.BLOCKED, Status.BLOCKED, Status.BLOCKED
    ]
    assert runner.run.call_args_list == [
        call(task, recorder.task_log(task)) for task in tuple(Task)[:3]
    ]
    recorder.finish(BuildRequest(Scope.ALL), selected, result, 0.01, 0.02, 0.03, {})
    report = json.loads((recorder.output / "run.json").read_text())
    assert report["passed"] is False
    assert len(report["results"]) == 6
    assert report["results"][1]["exit_code"] == 1
    events = [json.loads(line) for line in (recorder.output / "logs/events.jsonl").read_text().splitlines()]
    assert events[-1]["event"] == "run_finished"


def test_process_adapter_records_real_failure(tmp_path):
    recorder = RunRecorder(tmp_path / "run")
    runner = SubprocessRunner(tmp_path, {
        Task.LIBRARY_BUILD: (sys.executable, "-c", "import sys; print('out'); print('err', file=sys.stderr); sys.exit(7)")
    })
    result = execute(BuildPlan((Task.LIBRARY_BUILD,)), runner, recorder)
    assert result.tasks[0].exit_code == 7
    log = recorder.task_log(Task.LIBRARY_BUILD).read_text()
    assert "out" in log and "err" in log


def test_process_start_error(tmp_path):
    recorder = RunRecorder(tmp_path / "run")
    runner = Mock(spec=TaskRunner)
    runner.run.side_effect = OSError("not available")
    result = execute(BuildPlan((Task.LIBRARY_BUILD, Task.LIBRARY_TEST)), runner, recorder)
    assert [r.status for r in result.tasks] == [Status.FAILED, Status.BLOCKED]
    assert "not available" in result.tasks[0].reason
    assert runner.run.call_count == 1


def test_parallel_independent_tasks_overlap_and_dependencies_wait(tmp_path):
    from threading import Barrier, Lock

    rendezvous = Barrier(2, timeout=5)
    lock = Lock()
    finished = set()

    class ConcurrentStub:
        def run(self, task, log):
            with lock:
                if task in (Task.CI_UNIT, Task.CI_BDD):
                    assert Task.CI_BUILD in finished
                if task == Task.LIBRARY_BUILD:
                    assert {Task.CI_UNIT, Task.CI_BDD} <= finished
                if task == Task.LIBRARY_TEST:
                    assert Task.LIBRARY_BUILD in finished
                if task == Task.DOCS_BUILD:
                    assert {Task.CI_UNIT, Task.CI_BDD, Task.LIBRARY_TEST} <= finished
            if task in (Task.CI_UNIT, Task.CI_BDD):
                rendezvous.wait()
            with lock:
                finished.add(task)
            return 0

    recorder = RunRecorder(tmp_path / "run")
    result = execute(BuildPlan(tuple(Task)), ConcurrentStub(), recorder, workers=2)
    assert result.passed
    assert [r.task for r in result.tasks] == list(Task)
    events = [json.loads(line) for line in (recorder.output / "logs/events.jsonl").read_text().splitlines()]
    pair = [e for e in events if e["task"] in ("ci-unit", "ci-bdd")]
    assert [e["event"] for e in pair] == [
        "task_started", "task_started", "task_finished", "task_finished"
    ]


def test_parallel_failure_still_runs_independent_test(tmp_path):
    from threading import Barrier

    rendezvous = Barrier(2, timeout=5)

    class FailureStub:
        def run(self, task, log):
            if task in (Task.CI_UNIT, Task.CI_BDD):
                rendezvous.wait()
            return int(task == Task.CI_UNIT)

    result = execute(BuildPlan(tuple(Task)), FailureStub(),
                     RunRecorder(tmp_path / "run"), workers=2)
    assert [r.status for r in result.tasks] == [
        Status.PASSED, Status.FAILED, Status.PASSED, Status.BLOCKED, Status.BLOCKED, Status.BLOCKED
    ]


def test_source_tests_do_not_require_packaging(tmp_path):
    """executor-01: Selected source tests run without their unselected wheel prerequisite."""
    runner = Mock(spec=TaskRunner)
    runner.run.return_value = 0
    recorder = RunRecorder(tmp_path / "run")
    tasks = (Task.CI_UNIT, Task.CI_BDD)
    result = execute(BuildPlan(tasks), runner, recorder, workers=1)
    assert result.passed
    assert [r.task for r in result.tasks] == list(tasks)
    assert runner.run.call_args_list == [call(task, recorder.task_log(task)) for task in tasks]
    assert not (recorder.output / "products").exists()
