"""
---
kind: implementation
component: job
purpose: "Validate a selected job and its checkout revision, invoke the native Woodpecker CLI once, and retain the actual workflow selection, exit status, timing and test evidence. Do not schedule work or infer success from a dispatch."
context:
  architecture: ci/docs/architecture/job.md
  requirements: ci/docs/design/job.yml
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

from ..reporting.build_trigger import load_trigger
from ..reporting.layout import output_directory
from ..reporting.recorder import RunRecorder
from ..reporting.summary import job_summary, junit_counts
from ..storage.manifest import write_manifest
from ..storage.workflow_evidence import read_workflow_results
from .job_selection import parse_selection
from .process import run_process
from .yaml_loader import UniqueLoader


def load_job(root: Path, request_file: str = ".ci/pr.yml") -> tuple[list[Path], dict[str, str]]:
    """Load one job definition and resolve its native workflow files.

    Implements job-01.

    Args:
        root: Repository checkout containing the selected job file and .woodpecker.
        request_file: Repository-relative path chosen by the calling entry point.

    Returns:
        Ordered workflow paths and string parameter values from the job file.

    Raises:
        ValueError: Malformed YAML, invalid workflow names or parameters, missing
            workflow definitions or linked workflow files.
        OSError: Job file cannot be read.

    No workflow is executed here. Job selection policy belongs to execute_job().
    """
    try:
        request = yaml.load((root / request_file).read_text(encoding="utf-8"), Loader=UniqueLoader)
    except yaml.YAMLError as exc:
        raise ValueError("Invalid job file") from exc
    if not isinstance(request, dict) or set(request) != {"workflows", "parameters"}:
        raise ValueError("Job file requires workflows and parameters")
    names = request["workflows"]
    parameters = request["parameters"]
    if (
        not isinstance(names, list)
        or not names
        or any(not isinstance(n, str) or not re.fullmatch(r"[a-z][a-z0-9-]*", n) for n in names)
        or len(set(names)) != len(names)
    ):
        raise ValueError("Select unique workflow names")
    if not isinstance(parameters, dict) or any(
        not isinstance(k, str)
        or not re.fullmatch(r"[A-Z][A-Z0-9_]*", k)
        or k == "JOB_OUTPUT"
        or k.startswith(("CI_", "WOODPECKER_"))
        or not isinstance(v, str)
        or "\x00" in v
        for k, v in parameters.items()
    ):
        raise ValueError("Parameters must be non-reserved uppercase names and string values")
    return workflow_paths(root, names), parameters


def workflow_paths(root: Path, names: list[str]) -> list[Path]:
    """Resolve previously validated workflow names in checkout order.

    Args:
        root: Checkout containing .woodpecker.
        names: Workflow stems already validated by load_job() or parse_selection().

    Returns:
        Corresponding existing YAML file paths, preserving input order.

    Raises:
        ValueError: The workflow directory or a selected file is a symlink,
            or a selected file is missing.
    """
    directory = root / ".woodpecker"
    paths = [directory / (name + ".yml") for name in names]
    if directory.is_symlink() or any(not p.is_file() or p.is_symlink() for p in paths):
        raise ValueError("Unknown or linked Woodpecker workflow")
    return paths


def execute_job(
    root: Path,
    output: Path,
    *,
    expected_revision: str | None = None,
    pr: int | None = None,
    request_file: str | None = None,
    selection: str | None = None,
) -> int:
    """Execute one native Woodpecker invocation and retain observed evidence.

    Implements job-01.
    Implements job-02.
    Implements job-03.
    Implements job-06.

    Args:
        root: Existing source checkout; no additional clone is performed.
        output: New evidence directory; an existing directory is not overwritten.
        expected_revision: Optional exact HEAD required before workflow execution.
        pr: Optional PR identity for the retained report.
        request_file: One supported standard or custom job path; defaults to
            .ci/pr.yml when no explicit selection is supplied.
        selection: Explicit workflow names and test selectors, mutually exclusive
            with request_file.

    Returns:
        Native process exit code, or 1 when no process exit code was obtained.

    Raises:
        ValueError: Conflicting selection modes or unsupported request file.
        OSError: Evidence initialization or persistence fails.

    After evidence initialization, expected source and execution errors are
    recorded rather than re-raised. Record the selected request hash, actual
    checkout identity, observed timing, native test counts and manifest under
    output. A mismatched expected revision must not invoke Woodpecker.
    """
    if selection is not None and request_file is not None:
        raise ValueError("Select a job file or explicit workflows, not both")
    if selection is None:
        request_file = request_file or ".ci/pr.yml"
        if request_file not in (
            ".ci/pr.yml",
            ".ci/dev.yml",
            ".ci/main.yml",
            "job.pr.yml",
            "job.dev.yml",
        ):
            raise ValueError("Unknown job request file")
    root, output = root.resolve(), output.resolve()
    start = perf_counter()
    recorder = RunRecorder(output)
    evidence = {
        "schema_version": 1,
        "engine": "woodpecker",
        "repository": os.getenv("GITHUB_REPOSITORY", "local"),
        "event": os.getenv("GITHUB_EVENT_NAME", "local"),
        "ref": os.getenv("CI_SOURCE_REF", os.getenv("GITHUB_REF", "local")),
        "run_id": os.getenv("GITHUB_RUN_ID", "local"),
        "run_attempt": os.getenv("GITHUB_RUN_ATTEMPT", "local"),
        "pr": pr,
        "request_file": request_file,
        "revision": None,
        "workflows": [],
        "parameters": {},
        "exit_code": None,
        "duration_s": None,
        "passed": False,
    }
    trigger = load_trigger(os.environ)
    if trigger is not None:
        evidence["build_trigger"] = trigger
    try:
        revision = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=root, text=True
        ).strip()
        evidence["revision"] = revision
        evidence["source_state"] = (
            "dirty"
            if subprocess.check_output(
                ["git", "status", "--porcelain"], cwd=root, text=True
            ).strip()
            else "clean"
        )
        if expected_revision is not None and revision != expected_revision:
            raise ValueError("Checkout revision does not match request")
        if selection is None:
            paths, parameters = load_job(root, request_file)
            request_bytes = (root / request_file).read_bytes()
        else:
            evidence["selection"] = selection
            names, parameters = parse_selection(selection)
            paths = workflow_paths(root, names)
            request_bytes = json.dumps(
                {"workflows": names, "parameters": parameters},
                sort_keys=True,
                separators=(",", ":"),
            ).encode("utf-8")
        evidence.update(
            workflows=[p.stem for p in paths],
            parameters=parameters,
            job_sha256=hashlib.sha256(request_bytes).hexdigest(),
        )
        command = [
            "woodpecker-cli",
            "exec",
            "--backend-engine",
            "local",
            "--repo-path",
            str(root),
            "--pipeline-event",
            "manual",
        ]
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
                code = run_process(
                    root, [*command, selected], output / "logs/woodpecker.log", label="woodpecker"
                )
                evidence.update(exit_code=code, passed=code == 0)
            finally:
                evidence["duration_s"] = perf_counter() - begin
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        evidence["error"] = str(exc)
    finally:
        evidence["total_s"] = perf_counter() - start
        try:
            results = read_workflow_results(output, evidence["workflows"])
            evidence["workflow_results"] = results
            if evidence["exit_code"] == 0 and any(
                result["exit_code"] != 0 for result in results.values()
            ):
                raise ValueError("Workflow result contradicts successful job")
        except (OSError, ValueError) as exc:
            evidence["passed"] = False
            evidence["workflow_evidence_error"] = str(exc)
            evidence["error"] = str(exc)
        finished = evidence.copy()
        finished["source_event"] = finished.pop("event")
        recorder.event("job_finished", **finished)
        reports = output / "reports"
        reports.mkdir(exist_ok=True)
        counts = junit_counts(sorted((output / "tests").rglob("*.xml")))
        evidence["test_counts"] = (
            dict(zip(("passed", "failed", "errors", "skipped"), counts, strict=True))
            if counts is not None
            else None
        )
        if (
            request_file == ".ci/main.yml"
            and evidence["ref"] == "refs/heads/main"
            and evidence["event"] in ("push", "workflow_dispatch")
        ):
            evidence.update(publication_environment="main", publication_policy="full")
        if os.getenv("PR_HEAD_SHA"):
            evidence["pr_head"] = os.environ["PR_HEAD_SHA"]
        (output / "job.json").write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
        summary = "\n\n".join(job_summary(evidence)) + "\n"
        (reports / "summary.md").write_text(summary, encoding="utf-8")
        write_manifest(output)
    if "workflow_evidence_error" in evidence:
        return 1
    return evidence["exit_code"] if evidence["exit_code"] is not None else 1


def job_cli(argv: list[str]) -> int:
    """Translate job CLI arguments into an execute_job() call.

    Args:
        argv: Arguments after the job subcommand, without the executable name.

    Returns:
        The execution status returned by execute_job().

    Argparse rejects unknown options and conflicting selection modes. No
    separate source checkout or job-selection policy is introduced here.
    """
    parser = argparse.ArgumentParser(prog="python -m ci job")
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--output", type=Path)
    parser.add_argument("--expected-revision")
    parser.add_argument("--pr", type=int)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--request",
        choices=(".ci/pr.yml", ".ci/dev.yml", ".ci/main.yml", "job.pr.yml", "job.dev.yml"),
    )
    mode.add_argument("--selection", help="Workflow names and optional test selectors")
    args = parser.parse_args(argv)
    return execute_job(
        args.root,
        args.output or output_directory(root=args.root),
        expected_revision=args.expected_revision,
        pr=args.pr,
        request_file=args.request,
        selection=args.selection,
    )
