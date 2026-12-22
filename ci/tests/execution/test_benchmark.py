"""Verify comparison orchestration without recursively running the CI suite.

---
kind: tests
component: benchmark
purpose: "Verify comparison orchestration without recursively running the CI suite."
context:
  architecture: ci/docs/architecture/execution.md
  requirements: ci/docs/requirements/benchmark.yml
---
"""

import json
from pathlib import Path

from ci.ci_tools.execution.benchmark import benchmark
from ci.ci_tools.model import Task


def fake_build(calls, *, fail=False):
    def build(argv):
        workers = argv[argv.index("--workers") + 1]
        output = Path(argv[argv.index("--output") + 1])
        calls.append(workers)
        assert "--prepare" not in argv
        output.mkdir()
        (output / "run.json").write_text(json.dumps({
            "metadata": {"revision": "rev", "source_state": "clean", "workers": workers},
            "plan": {"tasks": [t.value for t in Task]}, "passed": not fail,
            "timing_s": {"execution": 2.0 if workers == "1" else 1.0, "setup": 0.0},
        }), encoding="utf-8")
        return int(fail)
    return build


def test_paired_alternating_order_and_medians(tmp_path):
    calls = []
    output = tmp_path / "bench"
    result = benchmark(tmp_path, output, 3, fake_build(calls))
    assert calls == ["1", "2", "2", "1", "1", "2"]
    assert result["passed"] is True
    assert result["median_execution_s"] == {"1": 2.0, "2": 1.0}
    assert len(result["samples"]) == 6
    assert json.loads((output / "benchmark.json").read_text()) == result


def test_failed_sample_invalidates_comparison(tmp_path):
    calls = []
    output = tmp_path / "bench"
    result = benchmark(tmp_path, output, 3, fake_build(calls, fail=True))
    assert calls == ["1"]
    assert result["passed"] is False
    assert "median_execution_s" not in result
    assert len(result["samples"]) == 1
