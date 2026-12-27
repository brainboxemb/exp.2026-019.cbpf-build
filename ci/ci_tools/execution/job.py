"""
---
kind: implementation
component: job
purpose: >-
  Check the selected job and Git commit, run Woodpecker once, and write job.json,
  logs, test counts and the build report.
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
from enum import StrEnum
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from typing import Self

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


class JobDefinition(StrEnum):
    """The job files that can be run in the current repository."""

    PR = ".ci/pr.yml"
    DEV = ".ci/dev.yml"
    MAIN = ".ci/main.yml"
    PR_CUSTOM = "job.pr.yml"
    DEV_CUSTOM = "job.dev.yml"

    @classmethod
    def from_path(cls, path: str) -> Self:
        """Reject any file outside the five supported job definitions."""
        try:
            return cls(path)
        except ValueError as exc:
            raise ValueError("Unknown job request file") from exc


def load_job(
    root: Path, request_file: str = JobDefinition.PR
) -> tuple[list[Path], dict[str, str]]:
    """Read a job YAML file and find the selected files in .woodpecker/.

    Implements job-01.

    Args:
        root: Repository checkout containing the selected job file and .woodpecker.
        request_file: Job file path relative to the repository root.

    Returns:
        Ordered workflow paths and string parameter values from the job file.

    Raises:
        ValueError: Malformed YAML, invalid workflow names or parameters, missing
            workflow definitions or linked workflow files.
        OSError: Job file cannot be read.

    This function reads configuration only; JobExecution.run() runs the workflows.
    """
    definition = JobDefinition.from_path(request_file)
    try:
        request = yaml.load((root / definition).read_text(encoding="utf-8"), Loader=UniqueLoader)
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
    """Find the selected .woodpecker YAML files in the requested order.

    Args:
        root: Checkout containing .woodpecker.
        names: Workflow names without .yml, checked by load_job() or parse_selection().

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


class JobExecution:
    """Run one build in an existing checkout and write its results to a new directory."""

    def __init__(
        self,
        root: Path,
        output: Path,
        *,
        expected_revision: str | None = None,
        pr: int | None = None,
        request_file: str | None = None,
        selection: str | None = None,
    ) -> None:
        """Check the request options without starting a build or creating files."""
        if selection is not None and request_file is not None:
            raise ValueError("Select a job file or explicit workflows, not both")
        self.definition = (
            JobDefinition.from_path(request_file or JobDefinition.PR) if selection is None else None
        )
        self.root = root.resolve()
        self.output = output.resolve()
        self.expected_revision = expected_revision
        self.pr = pr
        self.selection = selection
        self.result: dict = {}

    def run(self) -> int:
        """Check HEAD, run Woodpecker once and write the reports.

        Implements job-01.
        Implements job-02.
        Implements job-03.
        Implements job-06.

        The output directory must not exist. Return the actual Woodpecker exit
        code, or 1 if execution cannot start or the workflow results are invalid.
        """
        start = perf_counter()
        recorder = RunRecorder(self.output)
        self._start_result()
        try:
            self._check_checkout()
            paths, parameters = self._select_workflows()
            self._run_woodpecker(paths, parameters, recorder)
        except (OSError, ValueError, subprocess.CalledProcessError) as exc:
            self.result["error"] = str(exc)
        finally:
            self._write_results(recorder, start)
        if "workflow_evidence_error" in self.result:
            return 1
        code = self.result["exit_code"]
        return code if code is not None else 1

    def _start_result(self) -> None:
        """Record the job request and the GitHub run before checking the checkout."""
        self.result = {
            "schema_version": 1,
            "engine": "woodpecker",
            "repository": os.getenv("GITHUB_REPOSITORY", "local"),
            "event": os.getenv("GITHUB_EVENT_NAME", "local"),
            "ref": os.getenv("CI_SOURCE_REF", os.getenv("GITHUB_REF", "local")),
            "run_id": os.getenv("GITHUB_RUN_ID", "local"),
            "run_attempt": os.getenv("GITHUB_RUN_ATTEMPT", "local"),
            "pr": self.pr,
            "request_file": self.definition.value if self.definition is not None else None,
            "revision": None,
            "workflows": [],
            "parameters": {},
            "exit_code": None,
            "duration_s": None,
            "passed": False,
        }
        trigger = load_trigger(os.environ)
        if trigger is not None:
            self.result["build_trigger"] = trigger

    def _check_checkout(self) -> None:
        """Read HEAD and refuse a different commit before starting Woodpecker."""
        revision = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=self.root, text=True
        ).strip()
        self.result["revision"] = revision
        self.result["source_state"] = (
            "dirty"
            if subprocess.check_output(
                ["git", "status", "--porcelain"], cwd=self.root, text=True
            ).strip()
            else "clean"
        )
        if self.expected_revision is not None and revision != self.expected_revision:
            raise ValueError("Checkout revision does not match request")

    def _select_workflows(self) -> tuple[list[Path], dict[str, str]]:
        """Read the selected workflows and record the request checksum."""
        if self.definition is not None:
            paths, parameters = load_job(self.root, self.definition)
            request_bytes = (self.root / self.definition).read_bytes()
        else:
            self.result["selection"] = self.selection
            names, parameters = parse_selection(self.selection)
            paths = workflow_paths(self.root, names)
            request_bytes = json.dumps(
                {"workflows": names, "parameters": parameters},
                sort_keys=True,
                separators=(",", ":"),
            ).encode("utf-8")
        self.result.update(
            workflows=[p.stem for p in paths],
            parameters=parameters,
            job_sha256=hashlib.sha256(request_bytes).hexdigest(),
        )
        return paths, parameters

    def _run_woodpecker(
        self, paths: list[Path], parameters: dict[str, str], recorder: RunRecorder
    ) -> None:
        """Pass only the selected YAML files to one Woodpecker command."""
        command = [
            "woodpecker-cli",
            "exec",
            "--backend-engine",
            "local",
            "--repo-path",
            str(self.root),
            "--pipeline-event",
            "manual",
        ]
        for key, value in {**parameters, "JOB_OUTPUT": self.output.as_posix()}.items():
            command.extend(("--env", f"{key}={value}"))
        recorder.event(
            "job_started", revision=self.result["revision"], workflows=self.result["workflows"]
        )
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
                    self.root,
                    [*command, selected],
                    self.output / "logs/woodpecker.log",
                    label="woodpecker",
                )
                self.result.update(exit_code=code, passed=code == 0)
            finally:
                self.result["duration_s"] = perf_counter() - begin

    def _write_results(self, recorder: RunRecorder, start: float) -> None:
        """Save job.json, test counts, the Markdown report and file checksums."""
        self.result["total_s"] = perf_counter() - start
        try:
            results = read_workflow_results(self.output, self.result["workflows"])
            self.result["workflow_results"] = results
            if self.result["exit_code"] == 0 and any(
                result["exit_code"] != 0 for result in results.values()
            ):
                raise ValueError("Workflow result contradicts successful job")
        except (OSError, ValueError) as exc:
            self.result["passed"] = False
            self.result["workflow_evidence_error"] = str(exc)
            self.result["error"] = str(exc)
        finished = self.result.copy()
        finished["source_event"] = finished.pop("event")
        recorder.event("job_finished", **finished)
        reports = self.output / "reports"
        reports.mkdir(exist_ok=True)
        counts = junit_counts(sorted((self.output / "tests").rglob("*.xml")))
        self.result["test_counts"] = (
            dict(zip(("passed", "failed", "errors", "skipped"), counts, strict=True))
            if counts is not None
            else None
        )
        if (
            self.definition == JobDefinition.MAIN
            and self.result["ref"] == "refs/heads/main"
            and self.result["event"] in ("push", "workflow_dispatch")
        ):
            self.result.update(publication_environment="main", publication_policy="full")
        if os.getenv("PR_HEAD_SHA"):
            self.result["pr_head"] = os.environ["PR_HEAD_SHA"]
        (self.output / "job.json").write_text(
            json.dumps(self.result, indent=2) + "\n", encoding="utf-8"
        )
        summary = "\n\n".join(job_summary(self.result)) + "\n"
        (reports / "summary.md").write_text(summary, encoding="utf-8")
        write_manifest(self.output)


def execute_job(
    root: Path,
    output: Path,
    *,
    expected_revision: str | None = None,
    pr: int | None = None,
    request_file: str | None = None,
    selection: str | None = None,
) -> int:
    """Run a JobExecution using the existing function interface."""
    return JobExecution(
        root,
        output,
        expected_revision=expected_revision,
        pr=pr,
        request_file=request_file,
        selection=selection,
    ).run()


def job_cli(argv: list[str]) -> int:
    """Parse the job command's arguments and call execute_job().

    Args:
        argv: Arguments after the job subcommand, without the executable name.

    Returns:
        The exit code returned by execute_job().

    Argparse rejects unknown options and use of --request with --selection.
    """
    parser = argparse.ArgumentParser(prog="python -m ci job")
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--output", type=Path)
    parser.add_argument("--expected-revision")
    parser.add_argument("--pr", type=int)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--request", choices=list(JobDefinition))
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
