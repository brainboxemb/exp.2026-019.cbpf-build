"""Single local/hosted build entry point."""

import argparse
import logging
import os
import subprocess
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from cbpf_ci.adapters.process import SubprocessRunner
from cbpf_ci.adapters.project import commands
from cbpf_ci.execution.executor import execute
from cbpf_ci.model import BuildRequest, Scope
from cbpf_ci.planning.planner import plan
from cbpf_ci.reporting.recorder import RunRecorder


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scope", choices=list(Scope), default=Scope.ALL)
    parser.add_argument("--changed", action="append", default=[], metavar="PATH")
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.scope != Scope.CHANGED and args.changed:
        parser.error("--changed requires --scope changed")
    root = args.root.resolve()
    output = (args.output or root / "ci/_output" / uuid4().hex).resolve()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    start = perf_counter()
    recorder = RunRecorder(output)
    request = BuildRequest(Scope(args.scope), tuple(args.changed))
    revision = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True,
                              text=True, check=True).stdout.strip()
    metadata = {"revision": revision, "run_id": os.getenv("GITHUB_RUN_ID", "local"),
                "run_attempt": os.getenv("GITHUB_RUN_ATTEMPT", "local")}
    recorder.event("run_started", scope=request.scope, **metadata)
    planning_start = perf_counter()
    selected = plan(request)
    planning_s = perf_counter() - planning_start
    recorder.event("plan_ready", tasks=selected.tasks, duration_s=planning_s)
    execution_start = perf_counter()
    result = execute(selected, SubprocessRunner(root, commands(output)), recorder)
    execution_s = perf_counter() - execution_start
    recorder.finish(request, selected, result, planning_s, execution_s,
                    perf_counter() - start, metadata)
    return 0 if result.passed else 1
