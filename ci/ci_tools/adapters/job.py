"""Delegate explicit job requests to the native Woodpecker CLI.

---
kind: implementation
component: job
purpose: "Validate a job request and record one Woodpecker invocation."
context:
  architecture: ci/docs/architecture/job.md
  requirements: ci/docs/requirements/job.yml
---
"""

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

import yaml

from .process import run_process
from ..planning.yaml_loader import UniqueLoader
from ..reporting.layout import output_directory
from ..reporting.recorder import RunRecorder
from ..reporting.summary import junit_counts, table
from ..reporting.manifest import write_manifest


def load_job(root: Path, request_file: str = "job.yml") -> tuple[list[Path], dict[str, str]]:
    """Validate the request and resolve only the named native workflows.

    Implements job-01.
    """
    try:
        request = yaml.load((root / request_file).read_text(encoding="utf-8"), Loader=UniqueLoader)
    except yaml.YAMLError as exc:
        raise ValueError("Invalid job.yml") from exc
    if not isinstance(request, dict) or set(request) != {"workflows", "parameters"}:
        raise ValueError("job.yml requires workflows and parameters")
    names = request["workflows"]
    parameters = request["parameters"]
    if (not isinstance(names, list) or not names
            or any(not isinstance(n, str) or not re.fullmatch(r"[a-z][a-z0-9-]*", n) for n in names)
            or len(set(names)) != len(names)):
        raise ValueError("Select unique workflow names")
    if not isinstance(parameters, dict) or any(
        not isinstance(k, str) or not re.fullmatch(r"[A-Z][A-Z0-9_]*", k)
        or k == "JOB_OUTPUT" or k.startswith(("CI_", "WOODPECKER_"))
        or not isinstance(v, str) or "\x00" in v for k, v in parameters.items()
    ):
        raise ValueError("Parameters must be non-reserved uppercase names and string values")
    directory = root / ".woodpecker"
    paths = [directory / (name + ".yml") for name in names]
    if directory.is_symlink() or any(not p.is_file() or p.is_symlink() for p in paths):
        raise ValueError("Unknown or linked Woodpecker workflow")
    return paths, parameters


def execute_job(root: Path, output: Path, *, expected_revision: str | None = None,
                pr: int | None = None, request_file: str = "job.yml") -> int:
    """Run only the selected workflows and retain their actual aggregate evidence.

    Implements job-01.
    Implements job-02.
    """
    if request_file not in ("job.yml", "ci/main-job.yml"):
        raise ValueError("Unknown job request file")
    root, output = root.resolve(), output.resolve()
    start = perf_counter()
    recorder = RunRecorder(output)
    evidence = {"schema_version": 1, "engine": "woodpecker",
                "repository": os.getenv("GITHUB_REPOSITORY", "local"),
                "event": os.getenv("GITHUB_EVENT_NAME", "local"),
                "ref": os.getenv("GITHUB_REF", "local"),
                "run_id": os.getenv("GITHUB_RUN_ID", "local"),
                "run_attempt": os.getenv("GITHUB_RUN_ATTEMPT", "local"),
                "pr": pr, "request_file": request_file, "revision": None, "workflows": [], "parameters": {},
                "exit_code": None, "duration_s": None, "passed": False}
    try:
        revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
        evidence["revision"] = revision
        evidence["source_state"] = ("dirty" if subprocess.check_output(
            ["git", "status", "--porcelain"], cwd=root, text=True).strip() else "clean")
        if expected_revision is not None and revision != expected_revision:
            raise ValueError("Checkout revision does not match request")
        paths, parameters = load_job(root, request_file)
        evidence.update(workflows=[p.stem for p in paths], parameters=parameters,
                        job_sha256=hashlib.sha256((root / request_file).read_bytes()).hexdigest())
        command = ["woodpecker-cli", "exec", "--backend-engine", "local",
                   "--repo-path", str(root), "--pipeline-event", "manual"]
        for key, value in {**parameters, "JOB_OUTPUT": output.as_posix()}.items():
            command.extend(("--env", f"{key}={value}"))
        recorder.event("job_started", revision=revision, workflows=evidence["workflows"])
        with TemporaryDirectory() as directory:
            if len(paths) == 1:
                selected = str(paths[0])
            else:
                for path in paths:
                    shutil.copyfile(path, Path(directory) / path.name)
                selected = directory
            begin = perf_counter()
            try:
                code = run_process(root, [*command, selected], output / "logs/woodpecker.log",
                                   label="woodpecker")
                evidence.update(exit_code=code, passed=code == 0)
            finally:
                evidence["duration_s"] = perf_counter() - begin
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        evidence["error"] = str(exc)
    finally:
        evidence["total_s"] = perf_counter() - start
        recorder.event("job_finished", **evidence)
        reports = output / "reports"
        reports.mkdir(exist_ok=True)
        counts = junit_counts(sorted((output / "tests").rglob("*.xml")))
        evidence["test_counts"] = dict(zip(("passed", "failed", "errors", "skipped"), counts)) if counts is not None else None
        if request_file == "ci/main-job.yml" and evidence["ref"] == "refs/heads/main" and evidence["event"] in ("push", "workflow_dispatch"):
            evidence.update(publication_environment="main", publication_policy="full")
        if os.getenv("PR_HEAD_SHA"):
            evidence["pr_head"] = os.environ["PR_HEAD_SHA"]
        (output / "job.json").write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
        lines = ["# Woodpecker job", table(("Property", "Value"), [
            ("Revision", evidence["revision"]), ("PR", pr),
            ("Workflows", ", ".join(evidence["workflows"])),
            ("Exit code", evidence["exit_code"]),
            ("Invocation seconds", evidence["duration_s"]),
            ("Error", evidence.get("error")),
        ]), "## Native test reports", table(("Passed", "Failed", "Errors", "Skipped"),
                                          [counts if counts is not None else (None,) * 4])]
        summary = "\n\n".join(lines) + "\n"
        (reports / "summary.md").write_text(summary, encoding="utf-8")
        write_manifest(output)
        if os.getenv("GITHUB_STEP_SUMMARY"):
            with Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a", encoding="utf-8") as file:
                file.write(summary)
    return evidence["exit_code"] if evidence["exit_code"] is not None else 1


def job_cli(argv: list[str]) -> int:
    """Execute the job in the checkout, not a separately selected scope."""
    parser = argparse.ArgumentParser(prog="python -m ci job")
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--output", type=Path)
    parser.add_argument("--expected-revision")
    parser.add_argument("--pr", type=int)
    parser.add_argument("--request", choices=("job.yml", "ci/main-job.yml"), default="job.yml")
    args = parser.parse_args(argv)
    return execute_job(args.root, args.output or output_directory(root=args.root),
                       expected_revision=args.expected_revision, pr=args.pr, request_file=args.request)
