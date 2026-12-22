"""Compare sequential and concurrent execution of the same prepared workload.

---
kind: implementation
component: benchmark
purpose: "Compare sequential and concurrent execution of the same prepared workload."
context:
  architecture: ci/docs/architecture/execution.md
  requirements: ci/docs/requirements/benchmark.yml
---
"""

import argparse
import json
import platform
from collections.abc import Callable
from pathlib import Path
from statistics import median
from uuid import uuid4

from ..model import Task


def benchmark(root: Path, output: Path, repeat: int,
              build: Callable[[list[str]], int]) -> dict:
    """Retain paired full builds and medians without reinstalling tools.

    Alternate worker order in a warm checkout. Each invocation gets its
    own output directory. Failed or inconsistent builds invalidate the
    comparison rather than silently dropping samples.
    """
    if repeat < 1:
        raise ValueError("repeat must be positive")
    output.mkdir(parents=True, exist_ok=False)
    report = {"repeat": repeat, "environment": "prepared same checkout",
              "python": platform.python_version(), "platform": platform.platform(),
              "samples": [], "passed": False}
    revision = None
    try:
        for index in range(repeat):
            for workers in ((1, 2) if index % 2 == 0 else (2, 1)):
                sample = output / f"pair-{index + 1}-workers-{workers}"
                code = build(["--root", str(root), "--output", str(sample),
                              "--scope", "all", "--workers", str(workers)])
                record = json.loads((sample / "run.json").read_text(encoding="utf-8"))
                metadata = record["metadata"]
                revision = revision or metadata["revision"]
                item = {"pair": index + 1, "workers": workers,
                        "report": f"{sample.name}/run.json", "exit_code": code,
                        "timing_s": record["timing_s"], "revision": metadata["revision"]}
                report["samples"].append(item)
                if (code or record["passed"] is not True
                        or metadata["revision"] != revision
                        or metadata["source_state"] != "clean"
                        or metadata["workers"] != str(workers)
                        or record["plan"]["tasks"] != [task.value for task in Task]
                        or record["timing_s"]["setup"] != 0):
                    raise ValueError(f"Invalid comparison sample: {sample.name}")
        report["revision"] = revision
        report["median_execution_s"] = {
            str(workers): median(s["timing_s"]["execution"] for s in report["samples"]
                                 if s["workers"] == workers)
            for workers in (1, 2)
        }
        report["passed"] = True
    except (OSError, ValueError, KeyError) as exc:
        report["error"] = str(exc)
    finally:
        (output / "benchmark.json").write_text(json.dumps(report, indent=2) + "\n",
                                                 encoding="utf-8")
    return report


def benchmark_cli(argv: list[str], build: Callable[[list[str]], int]) -> int:
    """Compare already prepared builds, on demand only."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n---\n", 1)[0], prog="python -m ci benchmark")
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--output", type=Path)
    parser.add_argument("--repeat", type=int, default=3, help="Paired repetitions")
    args = parser.parse_args(argv)
    if args.repeat < 1:
        parser.error("--repeat must be positive")
    root = args.root.resolve()
    output = (args.output or root / "build/benchmarks" / uuid4().hex).resolve()
    report = benchmark(root, output, args.repeat, build)
    print(json.dumps(report, indent=2))
    return int(not report["passed"])
