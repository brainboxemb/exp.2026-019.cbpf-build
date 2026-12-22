"""Single local/hosted build entry point."""

import argparse
import logging
import os
import subprocess
import sys
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from .adapters.changes import select_request
from .adapters.process import SubprocessRunner
from .adapters.project import commands, focused_command, prepare
from .execution.executor import execute
from .model import BuildRequest, BuildResult, Scope, Status, Task, TaskResult
from .planning.planner import plan
from .reporting.recorder import RunRecorder
from .reporting.layout import output_directory


def main() -> int:
    """Dispatch the repository-local build, setup and repository maintenance commands."""
    command = sys.argv[1:2]
    if command == ["build"]:
        if len(sys.argv) < 3:
            print("Usage: python -m ci build TARGET [options]", file=sys.stderr)
            return 2
        return build_main(["--target", sys.argv[2], *sys.argv[3:]])
    if command == ["context"]:
        from .reporting.context import context_cli
        return context_cli(sys.argv[2:])
    if command == ["hosted-publication"]:
        from .adapters.hosted_publication import hosted_cli
        return hosted_cli(sys.argv[2:])
    if command == ["partition"]:
        from .reporting.partition import partition_cli
        return partition_cli(sys.argv[2:])
    if command == ["report"]:
        from .reporting.summary import report_cli
        return report_cli(sys.argv[2:])
    if command == ["remote"]:
        from .commands.dispatcher import main as remote_main
        return remote_main()
    if command == ["benchmark"]:
        from .execution.benchmark import benchmark_cli
        return benchmark_cli(sys.argv[2:], build_main)
    if command == ["release"]:
        from .adapters.release import release_cli
        return release_cli(sys.argv[2:])
    if command == ["stage"]:
        from .adapters.stage import stage_cli
        return stage_cli(sys.argv[2:])
    if command == ["cleanup"]:
        from .adapters.cleanup import cleanup_cli
        return cleanup_cli(sys.argv[2:])
    if command == ["timing"]:
        from .reporting.hosted import timing_cli
        return timing_cli(sys.argv[2:])
    if command == ["merge"]:
        from .adapters.github import merge_cli
        return merge_cli(sys.argv[2:])
    if command == ["prepare"]:
        parser = argparse.ArgumentParser(description="Install pinned build tools.")
        parser.add_argument("--output", type=Path, required=True)
        args = parser.parse_args(sys.argv[2:])
        return prepare(Path.cwd(), args.output)
    if command == ["check-route"]:
        from .planning.policy import merge_method
        try:
            print(merge_method(os.environ["SOURCE"], os.environ["TARGET"],
                               same_repository=os.environ["SAME_REPO"] == "true"))
            return 0
        except (ValueError, KeyError) as exc:
            print(str(exc), file=sys.stderr)
            return 1
    return build_main(sys.argv[1:])


def build_main(argv: list[str]) -> int:
    """Execute a selected build scope and retain its observed results.

    Implements cli-01.
    Implements cli-02.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    selection_group = parser.add_mutually_exclusive_group()
    selection_group.add_argument("--scope", choices=[*Scope, "auto"], default=Scope.ALL)
    selection_group.add_argument("--target", help="Named target from build.yml, or auto")
    parser.add_argument("--test", help="Native pytest node/path or Behave feature location (ci-test only).")
    parser.add_argument("--changed", action="append", default=[], metavar="PATH")
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--output", type=Path)
    parser.add_argument("--workers", type=int, default=1,
                        help="Maximum concurrent independent tasks (default: 1).")
    parser.add_argument("--prepare", action="store_true",
                        help="Install build tools only after selecting nonempty work.")
    args = parser.parse_args(argv)
    if args.workers < 1:
        parser.error("--workers must be positive")
    if args.scope != Scope.CHANGED and args.changed:
        parser.error("--changed requires --scope changed")
    if args.test is not None and args.target != "ci-test":
        parser.error("--test requires the explicit ci-test target")
    if args.test is not None and os.getenv("GITHUB_ACTIONS") == "true" and os.getenv("GITHUB_EVENT_NAME") != "workflow_dispatch":
        parser.error("Focused hosted tests require manual dispatch")
    root = args.root.resolve()
    output = (args.output or output_directory(root=root)).resolve()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    start = perf_counter()
    recorder = RunRecorder(output)
    revision = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True,
                              text=True, check=True).stdout.strip()
    changes = subprocess.run(["git", "status", "--porcelain", "--untracked-files=normal"],
                             cwd=root, capture_output=True, text=True, check=True).stdout
    metadata = {"revision": revision, "source_state": "dirty" if changes.strip() else "clean", "run_id": os.getenv("GITHUB_RUN_ID", "local"),
                "run_attempt": os.getenv("GITHUB_RUN_ATTEMPT", "local"),
                "workers": str(args.workers)}
    metadata.update(repository=os.getenv("GITHUB_REPOSITORY", "local"),
                    event=os.getenv("GITHUB_EVENT_NAME", "local"),
                    ref=os.getenv("GITHUB_REF", "local"),
                    checkout_depth=os.getenv("CI_CHECKOUT_DEPTH", "local"))
    recorder.event("run_started", requested_scope=args.scope, requested_target=args.target, **metadata)
    planning_start = perf_counter()
    if args.target is not None:
        from .adapters.targets import resolve
        try:
            request, selected, selection = resolve(root, revision, os.environ, args.target)
            metadata.update(selection)
        except (OSError, ValueError) as exc:
            recorder.event("configuration_error", reason=str(exc))
            (output / "configuration-error.txt").write_text(str(exc) + "\n", encoding="utf-8")
            return 1
    elif args.scope == "auto":
        request, selection = select_request(root, revision, os.environ)
        metadata.update(selection)
    else:
        request = BuildRequest(Scope(args.scope), tuple(args.changed))
        metadata["selection_reason"] = "explicit scope"
    if args.target is None:
        selected = plan(request)
    task_commands = commands(output)
    if args.test is not None:
        try:
            if selected.tasks != (Task.CI_UNIT, Task.CI_BDD) or metadata.get("publication_policy") != "none":
                raise ValueError("Focused tests require the nonpublishing ci-test plan")
            task, command = focused_command(root, output, args.test)
            selected = BuildPlan((task,))
            task_commands[task] = command
            metadata["test_selection"] = args.test
            metadata["selection_reason"] = "focused test: " + args.test
        except (OSError, ValueError) as exc:
            recorder.event("configuration_error", reason=str(exc))
            (output / "configuration-error.txt").write_text(str(exc) + "\n", encoding="utf-8")
            return 1
    planning_s = perf_counter() - planning_start
    recorder.event("plan_ready", scope=request.scope, changed_paths=request.changed_paths,
                   tasks=selected.tasks, duration_s=planning_s,
                   reason=metadata["selection_reason"])
    setup_s = 0.0
    setup_code = 0
    if args.prepare and selected.tasks:
        setup_start = perf_counter()
        recorder.event("setup_started")
        try:
            setup_code = prepare(root, output, software=any(t != Task.DOCS_BUILD for t in selected.tasks),
                                 docs=Task.DOCS_BUILD in selected.tasks)
        except OSError as exc:
            setup_code = 1
            recorder.event("setup_error", reason=str(exc))
        setup_s = perf_counter() - setup_start
        recorder.event("setup_finished", exit_code=setup_code, duration_s=setup_s)
    else:
        recorder.event("setup_skipped", reason="no selected tasks" if not selected.tasks
                       else "tools prepared externally")
    execution_start = perf_counter()
    if setup_code:
        result = BuildResult(tuple(TaskResult(task, Status.BLOCKED, 0.0,
                            reason="Build tool preparation failed") for task in selected.tasks))
    else:
        result = execute(selected, SubprocessRunner(root, task_commands), recorder,
                         workers=args.workers)
    if metadata.get("target") == "context":
        from .reporting.context import generate
        from shutil import move
        generated = generate(root)
        move(generated["output"], output / "context")
        recorder.event("context_generated", **generated)
    execution_s = perf_counter() - execution_start
    recorder.finish(request, selected, result, planning_s, execution_s,
                    perf_counter() - start, metadata, setup_s=setup_s)
    if os.getenv("GITHUB_ACTIONS") != "true":
        from .reporting.summary import report
        report(output, "build", job_status="success" if result.passed else "failure")
    return 0 if result.passed else 1
