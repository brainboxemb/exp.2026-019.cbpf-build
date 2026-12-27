"""
---
kind: implementation
component: ci-tools
purpose: Run CI operations from local commands or authorized GitHub requests.
context:
  architecture: ci/docs/architecture.md
---
"""

import json
import os
import subprocess
from collections.abc import Mapping
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from ..publication.hosted_publication import PagesPublication, redeploy
from ..publication.release.operation import release
from ..publication.release.stage import stage
from ..reporting.hosted import collect
from ..reporting.layout import output_directory
from ..reporting.publication import PublicationReport
from ..reporting.recorder import RunRecorder
from ..reporting.summary import RunReport
from ..repository.cleanup.operation import cleanup
from ..repository.github import gh_json
from ..repository.merge.operation import merge_pr
from ..repository.merge.policy import merge_method
from ..storage.hosted import BuildStorage, StorageMode
from ..storage.partition import partition
from .dispatch import JobDispatch, WorkflowDispatch
from .model import (
    AttemptArguments,
    CleanupArguments,
    CommandAction,
    JobArguments,
    JobMode,
    JobTarget,
    MergeArguments,
    ReleaseArguments,
    Request,
)


class CIApplication:
    """The operations available to the local CLI and the remote command handler."""

    def __init__(self, environment: Mapping[str, str] | None = None) -> None:
        self.environment = os.environ if environment is None else environment

    def run_job(
        self,
        root: Path,
        output: Path | None = None,
        *,
        expected_revision: str | None = None,
        pr: int | None = None,
        request_file: str | None = None,
        selection: str | None = None,
    ) -> int:
        """Run the selected native workflows in the source checkout."""
        from ..execution.job import execute_job

        return execute_job(
            root,
            output or output_directory(root=root),
            expected_revision=expected_revision,
            pr=pr,
            request_file=request_file,
            selection=selection,
        )

    def generate_context(self, root: Path) -> dict:
        """Generate the source navigation index without running a job.

        Implements cli-01.
        """
        from ..documentation.context import ContextGenerator

        return ContextGenerator(root).run()

    def partition_output(self, source: Path, output: Path) -> None:
        """Split the saved build files into artifact groups."""
        partition(source, output)

    def render_report(self, output: Path, kind: str, *, job_status: str) -> str:
        """Write and return a report from saved output."""
        summary = self.environment.get("GITHUB_STEP_SUMMARY")
        destination = Path(summary) if summary else None
        return RunReport(output, kind, job_status=job_status).write(destination)

    def read_timing(self, repository: str, run: int, attempt: int | None = None) -> dict:
        """Read timing for a completed run."""
        return collect(repository, run, attempt)

    def stage_release(self, source: Path, output: Path, revision: str) -> dict:
        """Stage the verified wheels for the requested commit."""
        return stage(source, output, revision)

    def prepare_release(
        self,
        repository: str,
        run: int,
        attempt: int,
        revision: str,
        tag: str,
        output: Path,
        *,
        draft: bool = False,
        notes: Path | None = None,
    ) -> dict:
        """Prepare release files or create an explicitly requested draft."""
        return release(repository, run, attempt, revision, tag, output, draft=draft, notes=notes)

    def cleanup(
        self,
        repository: str,
        recorder: RunRecorder,
        *,
        apply: bool,
        target: tuple[str, str] | None = None,
        setup_git: bool = False,
    ) -> dict:
        """Preview or apply the checked branch cleanup."""
        return cleanup(repository, recorder, apply=apply, target=target, setup_git=setup_git)

    def run_cleanup(
        self, repository: str, *, apply: bool, target: tuple[str, str] | None = None
    ) -> dict:
        """Run local cleanup and retain its report, including errors."""
        recorder = RunRecorder(Path("build/commands") / ("cleanup-" + uuid4().hex))
        start = perf_counter()
        report = {"repository": repository, "apply": apply, "branches": [], "errors": []}
        recorder.event("cleanup_started", repository=repository, apply=apply)
        try:
            report.update(self.cleanup(repository, recorder, apply=apply, target=target))
        except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as exc:
            report["errors"].append(str(exc))
        report["duration_s"] = perf_counter() - start
        (recorder.output / "cleanup.json").write_text(
            json.dumps(report, indent=2) + "\n", encoding="utf-8"
        )
        recorder.event(
            "cleanup_finished", errors=len(report["errors"]), duration_s=report["duration_s"]
        )
        return report

    def run_merge(self, repository: str, number: int, *, dry_run: bool) -> dict:
        """Run a local merge check or merge and retain its report."""
        if number < 1:
            raise ValueError("PR number must be positive.")
        recorder = RunRecorder(Path("build/commands") / ("merge-" + uuid4().hex))
        start = perf_counter()
        evidence = {"repository": repository, "number": number, "dry_run": dry_run}
        recorder.event("merge_requested", **evidence)
        try:
            evidence.update(self.merge(repository, number, recorder, dry_run=dry_run))
            evidence["status"] = "planned" if dry_run else "merged"
        except (ValueError, KeyError, OSError, subprocess.CalledProcessError) as exc:
            evidence.update(status="failed", error=str(exc))
        evidence["duration_s"] = perf_counter() - start
        (recorder.output / "merge.json").write_text(
            json.dumps(evidence, indent=2) + "\n", encoding="utf-8"
        )
        recorder.event("merge_finished", **evidence)
        return evidence

    def save_timing(
        self, repository: str, run_id: int, attempt: int | None, output: Path | None
    ) -> Path:
        """Read timing and save it at the requested or default output path."""
        if run_id < 1 or (attempt is not None and attempt < 1):
            raise ValueError("Run and attempt numbers must be positive.")
        report = self.read_timing(repository, run_id, attempt)
        destination = output or Path("build/timing") / f"hosted-{run_id}-{report['attempt']}.json"
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        return destination

    def store_build(
        self,
        repository: str,
        run: int,
        attempt: int,
        output: Path,
        *,
        within_run: bool = False,
        local_source: Path | None = None,
        build_outcome: str | None = None,
    ) -> dict:
        """Save the current build output."""
        return BuildStorage(
            repository,
            run,
            attempt,
            output,
            within_run=within_run,
            local_source=local_source,
            build_outcome=build_outcome,
        ).run()

    def recover_build(self, repository: str, run: int, attempt: int, output: Path) -> dict:
        """Restore one exact earlier build without publishing."""
        return BuildStorage(repository, run, attempt, output, mode=StorageMode.RECOVERY).run()

    def publish_pages(self, repository: str, run: int, attempt: int, output: Path) -> dict:
        """Prepare the website from one verified saved attempt."""
        return PagesPublication(repository, run, attempt, output).run()

    def redeploy_pages(self, repository: str, output: Path) -> dict:
        """Prepare the existing website for redeployment."""
        return redeploy(repository, output)

    def check_route(self) -> str:
        """Check the merge route supplied by the workflow."""
        return merge_method(
            self.environment["SOURCE"],
            self.environment["TARGET"],
            same_repository=self.environment["SAME_REPO"] == "true",
        )

    def hosted_publication(self, output: Path, *, basic: bool, local_source: Path | None) -> dict:
        """Check the native event before storing build output or preparing Pages.

        Implements hosted-publication-03.
        """
        if local_source is not None and not basic:
            raise ValueError("--local-source requires --basic")
        event = json.loads(Path(self.environment["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
        repository = event["repository"]["full_name"]
        kind = self.environment["GITHUB_EVENT_NAME"]
        ref = self.environment["GITHUB_REF"]
        if basic:
            if not (
                (ref == "refs/heads/commands" and kind == "workflow_dispatch")
                or (ref == "refs/heads/main" and kind in ("push", "workflow_dispatch"))
            ):
                raise ValueError("Basic storage requires the trusted CI controller")
            report = self.store_build(
                repository,
                int(self.environment["GITHUB_RUN_ID"]),
                int(self.environment["GITHUB_RUN_ATTEMPT"]),
                output,
                within_run=True,
                local_source=local_source,
                build_outcome=(
                    self.environment["BUILD_OUTCOME"] if local_source is not None else None
                ),
            )
        else:
            if ref != "refs/heads/main" or kind != "workflow_dispatch":
                raise ValueError("Pages requires an explicit MAIN request")
            sender = event["sender"]
            if (
                sender["id"] != event["repository"]["owner"]["id"]
                and sender.get("login") != "github-actions[bot]"
            ):
                raise ValueError("Only owner or trusted command dispatch may request Pages")
            inputs = event["inputs"]
            if inputs["operation"] == "redeploy":
                report = self.redeploy_pages(repository, output)
            elif inputs["operation"] == "publish":
                report = self.publish_pages(
                    repository, int(inputs["run"]), int(inputs["attempt"]), output
                )
            else:
                raise ValueError("Unknown publication operation")
        PublicationReport(report).write(self.environment)
        return report

    def execute_remote(
        self,
        repository: str,
        recorder: RunRecorder,
        request: Request,
        *,
        origin: dict | None = None,
    ) -> dict:
        """Call the operation for the checked command arguments."""
        args = request.arguments
        match args:
            case JobArguments():
                return self._job(repository, args, origin)
            case MergeArguments():
                return self.merge(
                    repository,
                    args.number,
                    recorder,
                    dry_run=args.dry_run,
                    expected_head=args.expected_head,
                    verify_main=True,
                    origin=origin,
                )
            case CleanupArguments():
                return self.cleanup(
                    repository,
                    recorder,
                    apply=args.apply,
                    target=args.target,
                    setup_git=True,
                )
            case ReleaseArguments():
                return self._release(repository, recorder, args)
            case AttemptArguments():
                return self._attempt(repository, recorder, request.action, args)
        raise ValueError("Unsupported request")

    def _attempt(
        self, repository: str, recorder: RunRecorder, action: CommandAction, args: AttemptArguments
    ) -> dict:
        """Read timing, restore build files or request Pages for the selected run.

        Implements commands-04.
        Implements commands-06.
        """
        match action:
            case CommandAction.BUILD:
                subprocess.run(["gh", "auth", "setup-git"], check=True, capture_output=True)
                return self.recover_build(
                    repository, args.run, args.attempt, recorder.output / "storage"
                )
            case CommandAction.PUBLISH:
                WorkflowDispatch(
                    repository,
                    "publication.yml",
                    "main",
                    {"operation": "publish", "run": str(args.run), "attempt": str(args.attempt)},
                ).run()
                return {"run_id": args.run, "attempt": args.attempt, "state": "requested"}
            case CommandAction.TIMING:
                return self.read_timing(repository, args.run, args.attempt)
        raise ValueError("Unsupported request")

    def _job(self, repository: str, args: JobArguments, origin: dict | None) -> dict:
        """Find the current source and start only the requested job."""
        branch, revision = self._source(repository, args)
        return JobDispatch(
            repository,
            branch,
            revision,
            args.pr,
            mode=args.mode,
            selection=args.selection,
            origin=origin,
        ).run()

    def _source(self, repository: str, args: JobArguments) -> tuple[str, str]:
        """Resolve the current PR head or integrated branch, rejecting changed SHAs."""
        expected = args.expected_revision
        if args.target is JobTarget.PR:
            pr = gh_json("api", f"repos/{repository}/pulls/{args.pr}")
            if (
                pr["number"] != args.pr
                or pr["state"] != "open"
                or pr["base"]["ref"] != "dev"
                or pr["base"]["repo"]["full_name"] != repository
                or pr["head"]["repo"]["full_name"] != repository
                or (expected is not None and pr["head"]["sha"] != expected)
            ):
                raise ValueError("Expected current same-repository DEV PR head")
            return pr["head"]["ref"], pr["head"]["sha"]
        branch = args.target.value
        ref = gh_json("api", f"repos/{repository}/git/ref/heads/{branch}")
        revision = ref["object"]["sha"]
        if expected is not None and revision != expected:
            raise ValueError("Branch revision changed since request")
        return branch, revision

    def merge(
        self,
        repository: str,
        number: int,
        recorder: RunRecorder,
        *,
        dry_run: bool,
        expected_head: str | None = None,
        verify_main: bool = False,
        origin: dict | None = None,
    ) -> dict:
        """Merge a checked PR; the remote MAIN promotion also requests verification."""
        decision = merge_pr(
            repository, number, recorder, dry_run=dry_run, expected_head=expected_head
        )
        if verify_main and not dry_run and decision["target"] == "main":
            # A GITHUB_TOKEN merge may not trigger a push build.
            try:
                promotion = (
                    {**origin, "trigger": "promotion_verification"} if origin is not None else None
                )
                decision["verification"] = JobDispatch(
                    repository,
                    decision["target"],
                    decision["merge_sha"],
                    None,
                    origin=promotion,
                ).run()
            except (OSError, subprocess.CalledProcessError) as exc:
                decision["errors"] = ["Merge succeeded; CI dispatch failed: " + str(exc)]
        return decision

    def _release(self, repository: str, recorder: RunRecorder, args: ReleaseArguments) -> dict:
        notes = recorder.output / "release-notes.md"
        if args.draft:
            notes.write_text(
                f"Version {args.tag}\n\nVerified MAIN commit: {args.revision}\n"
                f"Build run: {args.attempt.run}, attempt: {args.attempt.attempt}\n",
                encoding="utf-8",
            )
        return self.prepare_release(
            repository,
            args.attempt.run,
            args.attempt.attempt,
            args.revision,
            args.tag,
            recorder.output / "release",
            draft=args.draft,
            notes=notes,
        )
