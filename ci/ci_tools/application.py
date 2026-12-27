"""
---
kind: implementation
component: ci-tools
purpose: Run CI operations from local commands or authorized GitHub requests.
context:
  architecture: ci/docs/architecture.md
---
"""

import base64
import json
import os
import subprocess
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from .commands.arguments import (
    AttemptArguments,
    CleanupArguments,
    CommandAction,
    JobArguments,
    JobMode,
    JobTarget,
    MergeArguments,
    ReleaseArguments,
)
from .commands.request import Request
from .execution.job_selection import parse_selection
from .publication.hosted_publication import PagesPublication, redeploy
from .publication.release.operation import release
from .publication.release.stage import stage
from .reporting.hosted import collect
from .reporting.recorder import RunRecorder
from .reporting.summary import RunReport
from .repository.cleanup.operation import cleanup
from .repository.github import gh_json
from .repository.merge.operation import merge_pr
from .repository.merge.policy import merge_method
from .storage.hosted import BuildStorage, StorageMode
from .storage.partition import partition


class CIApplication:
    """The operations available to the local CLI and the remote command handler."""

    def __init__(self, environment: Mapping[str, str] | None = None) -> None:
        self.environment = os.environ if environment is None else environment

    def run_job(
        self,
        root: Path,
        output: Path,
        *,
        expected_revision: str | None = None,
        pr: int | None = None,
        request_file: str | None = None,
        selection: str | None = None,
    ) -> int:
        """Run the selected native workflows in the source checkout."""
        from .execution.job import execute_job

        return execute_job(
            root,
            output,
            expected_revision=expected_revision,
            pr=pr,
            request_file=request_file,
            selection=selection,
        )

    def generate_context(self, root: Path) -> dict:
        """Generate the source navigation index without running a job.

        Implements cli-01.
        """
        from .documentation.context import ContextGenerator

        return ContextGenerator(root).run()

    def partition_output(self, source: Path, output: Path) -> None:
        """Split the saved build files into artifact groups."""
        partition(source, output)

    def render_report(
        self, output: Path, kind: str, *, job_status: str, github_summary: Path | None
    ) -> str:
        """Write and return a report from saved output."""
        return RunReport(output, kind, job_status=job_status).write(github_summary)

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
        event = json.loads(
            Path(self.environment["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8")
        )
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


@dataclass(frozen=True)
class WorkflowDispatch:
    """One GitHub workflow request and its named inputs."""

    repository: str
    workflow: str
    ref: str
    inputs: dict[str, str]

    def run(self) -> None:
        """Pass each input to gh as a separate argument, without a shell."""
        command = [
            "gh",
            "workflow",
            "run",
            self.workflow,
            "--repo",
            self.repository,
            "--ref",
            self.ref,
        ]
        for name, value in self.inputs.items():
            command.extend(("-f", f"{name}={value}"))
        subprocess.run(command, check=True, capture_output=True, text=True)


@dataclass(frozen=True)
class JobDispatch:
    """Start a CI job at an already resolved source commit."""

    repository: str
    branch: str
    revision: str
    pr: int | None
    mode: JobMode = JobMode.STANDARD
    selection: str | None = None
    origin: dict | None = None

    def __post_init__(self) -> None:
        main_mode_invalid = self.branch == "main" and self.mode is not JobMode.STANDARD
        selected = self.mode is JobMode.SELECTION
        if main_mode_invalid or selected != (self.selection is not None):
            raise ValueError("Incompatible job selection")
        if self.selection is not None:
            parse_selection(self.selection)

    def _can_forward_origin(self) -> bool:
        if self.origin is None:
            return False
        if self.branch != "main":
            return True
        # MAIN may still use the workflow from before build_origin was added.
        workflow = gh_json(
            "api",
            f"repos/{self.repository}/contents/.github/workflows/ci.yml?ref={self.revision}",
        )
        source = base64.b64decode(workflow["content"]).decode("utf-8")
        return "\n      build_origin:" in source

    def run(self) -> dict:
        """Dispatch the requested job and report the inputs, not a build result.

        Implements commands-06.
        Implements commands-09.
        """
        main = self.branch == "main"
        target = "job" if self.mode is JobMode.STANDARD else self.mode.value
        inputs = {"target": "main" if main else target, "expected_revision": self.revision}
        if not main:
            inputs.update(source_branch=self.branch, pr=str(self.pr or ""))
        if self.selection is not None:
            inputs["selection"] = self.selection
        forward = self._can_forward_origin()
        if forward:
            inputs["build_origin"] = json.dumps(self.origin, separators=(",", ":"))
        WorkflowDispatch(self.repository, "ci.yml", "main" if main else "commands", inputs).run()
        report = {
            "branch": self.branch,
            "revision": self.revision,
            "pr": self.pr,
            "mode": self.mode.value,
            "state": "requested",
        }
        if self.selection is not None:
            report["selection"] = self.selection
        if self.origin is not None:
            report["origin_forwarded"] = forward
        return report
