"""
---
kind: implementation
component: cli
purpose: Read local command-line arguments and show the result of CIApplication operations.
context:
  architecture: ci/docs/architecture/execution.md
  requirements: ci/docs/design/cli.yml
---
"""

import argparse
import json
import subprocess
import sys
from pathlib import Path

from .application import CIApplication, JobDefinition


class CLI:
    """Command-line interface for developers, repository owners and GitHub workflows.

    The use cases are defined in ci/docs/use-cases/. Comments below explain why
    each command exists, including workflow steps that support a larger use case.
    Parse arguments, call CIApplication and display the result.
    """

    def __init__(self, application: CIApplication) -> None:
        self.application = application

    def _parser(self) -> argparse.ArgumentParser:
        root_parser = argparse.ArgumentParser(description="Execute a job or repository operation.")
        commands = root_parser.add_subparsers(required=True)

        # Run and test the CI tool from a checkout (uc01-01, uc01-02).
        # GitHub uses the same command to execute the selected PR, DEV or MAIN job
        # (uc02-01, uc02-02, uc03-01, uc03-06). This runs work, not a GitHub dispatch.
        # Without a selection or request file, run the standard PR job.
        parser = commands.add_parser(
            "job", description="Run the selected workflows in the source checkout."
        )
        parser.set_defaults(handler=self._job, parser=parser)
        parser.add_argument("--root", type=Path, default=Path.cwd())
        parser.add_argument("--output", type=Path)
        parser.add_argument("--expected-revision")
        parser.add_argument("--pr", type=int)
        mode = parser.add_mutually_exclusive_group()
        mode.add_argument("--request", choices=list(JobDefinition))
        mode.add_argument("--selection", help="Workflow names and optional test selectors")

        # Find requirements, source code and tests in a checkout (uc03-07).
        # Generate the navigation index without running tests, building wheels or HTML.
        parser = commands.add_parser(
            "context", description="Generate the source navigation index without running a job."
        )
        parser.set_defaults(handler=self._context, parser=parser)
        parser.add_argument("--root", type=Path, default=Path.cwd())

        # GitHub workflow step: store the current build result (--basic, uc02-03),
        # or prepare Pages from an explicitly requested retained build (uc03-08).
        # The application reads and checks the GitHub event. This is not a local build.
        parser = commands.add_parser(
            "hosted-publication",
            description="Store build output or prepare Pages from a trusted GitHub event.",
        )
        parser.set_defaults(handler=self._hosted_publication, parser=parser)
        parser.add_argument("--output", type=Path, required=True)
        parser.add_argument(
            "--basic", action="store_true", help="Store output from the current trusted CI run."
        )
        parser.add_argument(
            "--local-source", type=Path, help="Store the current runner output directly."
        )

        # GitHub workflow step: split saved output for separate artifact uploads.
        # This lets the user retrieve reports without downloading wheels or HTML (uc02-03).
        parser = commands.add_parser(
            "partition", description="Split saved build output into artifact groups."
        )
        parser.set_defaults(handler=self._partition, parser=parser)
        parser.add_argument("--source", type=Path, required=True)
        parser.add_argument("--output", type=Path, required=True)

        # Read the result of a job or command from its existing output directory
        # (uc02-03). Show the report without repeating the original operation.
        parser = commands.add_parser("report", description="Write a report from saved output.")
        parser.set_defaults(handler=self._report, parser=parser)
        parser.add_argument("--kind", choices=("job", "command"), default="job")
        parser.add_argument("--output", type=Path, required=True)
        parser.add_argument("--job-status", default="local")

        # Prepare a software release from an exact successful MAIN run.
        # Check its commit, version and tag; create a draft only with --draft.
        # Release preparation is not a separate numbered use case in the current documents.
        parser = commands.add_parser(
            "release", description="Prepare release files or create an explicitly requested draft."
        )
        parser.set_defaults(handler=self._release, parser=parser)
        parser.add_argument("--repo", required=True)
        parser.add_argument("--run", type=int, required=True)
        parser.add_argument("--attempt", type=int, required=True)
        parser.add_argument("--revision", required=True)
        parser.add_argument("--tag", required=True)
        parser.add_argument("--output", type=Path, required=True)
        parser.add_argument("--draft", action="store_true")
        parser.add_argument("--notes", type=Path)

        # Reuse verified wheels from an existing build instead of rebuilding them.
        # This supports release preparation; the expected commit must match the saved build.
        parser = commands.add_parser(
            "stage", description="Stage verified wheels for the requested commit."
        )
        parser.set_defaults(handler=self._stage, parser=parser)
        parser.add_argument(
            "--source",
            type=Path,
            required=True,
            help="Directory containing job.json or retained run.json",
        )
        parser.add_argument("--output", type=Path, required=True, help="New staging directory")
        parser.add_argument("--revision", required=True, help="Exact expected source commit")

        # Remove obsolete remote branches (uc03-04).
        # Preview by default. Apply only when requested; a targeted branch needs its SHA.
        parser = commands.add_parser(
            "cleanup", description="Preview or apply the checked branch cleanup."
        )
        parser.set_defaults(handler=self._cleanup, parser=parser)
        parser.add_argument("--repo", required=True, metavar="OWNER/REPO")
        parser.add_argument("--apply", action="store_true", help="Delete eligible remote branches.")
        parser.add_argument(
            "--branch",
            nargs=2,
            metavar=("NAME", "HEAD_SHA"),
            help="Select one reviewed topic branch, even if unmerged.",
        )

        # Investigate how long a hosted CI run took (uc02-03).
        # Read the selected run and attempt and save the timing report as JSON.
        parser = commands.add_parser(
            "timing", description="Read timing for a completed run and save the report."
        )
        parser.set_defaults(handler=self._timing, parser=parser)
        parser.add_argument("run_id", type=int)
        parser.add_argument("--repo", required=True, metavar="OWNER/REPO")
        parser.add_argument("--attempt", type=int)
        parser.add_argument("--output", type=Path)

        # Check or merge a pull request (uc03-02); also used for MAIN merge checks
        # (part of uc03-05). Use --dry-run to check eligibility without merging.
        # The remote promotion flow separately requests MAIN verification.
        parser = commands.add_parser("merge", description="Check or merge a pull request.")
        parser.set_defaults(handler=self._merge, parser=parser)
        parser.add_argument("number", type=int)
        parser.add_argument("--repo", required=True, metavar="OWNER/REPO")
        parser.add_argument("--dry-run", action="store_true")

        # GitHub workflow entry point for owner-issued /ci commands.
        # Authorize the request, then dispatch the requested job or repository operation.
        # Covers the manual flows in uc03-01, uc03-02 and uc03-04 through uc03-08.
        # Activating a commands revision (uc03-03) is a separate guarded ref update.
        parser = commands.add_parser("remote", description="Handle an authorized GitHub command.")
        parser.set_defaults(handler=self._remote, parser=parser)

        # GitHub workflow step: check the permitted PR merge route and method.
        # Supports PR-to-DEV and DEV-to-MAIN operations (uc03-02, uc03-05).
        parser = commands.add_parser("check-route", description="Check the requested merge route.")
        parser.set_defaults(handler=self._check_route, parser=parser)
        return root_parser

    def _job(self, args: argparse.Namespace) -> int:
        return self.application.run_job(
            args.root,
            args.output,
            expected_revision=args.expected_revision,
            pr=args.pr,
            request_file=args.request,
            selection=args.selection,
        )

    def _context(self, args: argparse.Namespace) -> int:
        print(json.dumps(self.application.generate_context(args.root), indent=2))
        return 0

    def _hosted_publication(self, args: argparse.Namespace) -> int:
        parser = args.parser
        if args.local_source is not None and not args.basic:
            parser.error("--local-source requires --basic")
        report = self.application.hosted_publication(
            args.output, basic=args.basic, local_source=args.local_source
        )
        print(json.dumps(report, indent=2))
        return int(report["status"] != "success")

    def _partition(self, args: argparse.Namespace) -> int:
        self.application.partition_output(args.source, args.output)
        return 0

    def _report(self, args: argparse.Namespace) -> int:
        print(self.application.render_report(args.output, args.kind, job_status=args.job_status))
        return 0

    def _release(self, args: argparse.Namespace) -> int:
        parser = args.parser
        try:
            report = self.application.prepare_release(
                args.repo,
                args.run,
                args.attempt,
                args.revision,
                args.tag,
                args.output,
                draft=args.draft,
                notes=args.notes,
            )
        except (OSError, ValueError) as exc:
            parser.exit(1, f"Release failed: {exc}\n")
        print(json.dumps(report, indent=2))
        return int(report["status"] == "failed")

    def _stage(self, args: argparse.Namespace) -> int:
        parser = args.parser
        try:
            evidence = self.application.stage_release(args.source, args.output, args.revision)
        except (OSError, KeyError, ValueError) as exc:
            parser.exit(1, f"Staging failed: {exc}\n")
        print(json.dumps(evidence, indent=2))
        return 0

    def _cleanup(self, args: argparse.Namespace) -> int:
        target = tuple(args.branch) if args.branch else None
        report = self.application.run_cleanup(args.repo, apply=args.apply, target=target)
        print(json.dumps(report, indent=2))
        return int(bool(report["errors"]))

    def _timing(self, args: argparse.Namespace) -> int:
        parser = args.parser
        if args.run_id < 1 or (args.attempt is not None and args.attempt < 1):
            parser.error("Run and attempt numbers must be positive.")
        try:
            output = self.application.save_timing(args.repo, args.run_id, args.attempt, args.output)
        except (ValueError, KeyError, OSError, subprocess.CalledProcessError) as exc:
            parser.exit(1, f"Timing collection failed: {exc}\n")
        print(output)
        return 0

    def _merge(self, args: argparse.Namespace) -> int:
        if args.number < 1:
            args.parser.error("PR number must be positive.")
        evidence = self.application.run_merge(args.repo, args.number, dry_run=args.dry_run)
        print(json.dumps(evidence, indent=2))
        return int(evidence["status"] == "failed")

    def _remote(self, args: argparse.Namespace) -> int:
        from .commands.dispatcher import main as remote_main

        return remote_main(self.application)

    def _check_route(self, args: argparse.Namespace) -> int:
        try:
            print(self.application.check_route())
            return 0
        except (ValueError, KeyError) as exc:
            print(str(exc), file=sys.stderr)
            return 1

    def run(self, argv: list[str]) -> int:
        """Parse one command and return the application's result code."""
        args = self._parser().parse_args(argv)
        return args.handler(args)


def main(argv: list[str] | None = None) -> int:
    """Run the local CLI."""
    return CLI(CIApplication()).run(sys.argv[1:] if argv is None else argv)
