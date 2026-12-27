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
import os
import subprocess
import sys
from importlib import import_module
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from .application import CIApplication
from .documentation.header import module_purpose
from .execution.definition import JobDefinition
from .reporting.layout import output_directory
from .reporting.recorder import RunRecorder


class CLI:
    """The local interface: parse arguments, call the application and print results."""

    def __init__(self, application: CIApplication) -> None:
        self.application = application

    def _parser(self, argv: list[str]) -> argparse.ArgumentParser:
        root_parser = argparse.ArgumentParser(description="Execute a job or repository operation.")
        commands = root_parser.add_subparsers(required=True)

        def command(name, handler, purpose_module=None):
            # Only help needs the YAML header; the listener runs without PyYAML.
            description = None
            if purpose_module and argv[:1] == [name] and ("--help" in argv or "-h" in argv):
                description = module_purpose(import_module(purpose_module, __package__).__doc__)
            sub = commands.add_parser(name, description=description)
            sub.set_defaults(handler=handler, parser=sub)
            return sub

        parser = command("job", self._job)
        parser.add_argument("--root", type=Path, default=Path.cwd())
        parser.add_argument("--output", type=Path)
        parser.add_argument("--expected-revision")
        parser.add_argument("--pr", type=int)
        mode = parser.add_mutually_exclusive_group()
        mode.add_argument("--request", choices=list(JobDefinition))
        mode.add_argument("--selection", help="Workflow names and optional test selectors")

        parser = command("context", self._context, ".documentation.context")
        parser.add_argument("--root", type=Path, default=Path.cwd())

        parser = command(
            "hosted-publication", self._hosted_publication, ".publication.hosted_publication"
        )
        parser.add_argument("--output", type=Path, required=True)
        parser.add_argument(
            "--basic", action="store_true", help="Store output from the current trusted CI run."
        )
        parser.add_argument(
            "--local-source", type=Path, help="Store the current runner output directly."
        )

        parser = command("partition", self._partition, ".storage.partition")
        parser.add_argument("--source", type=Path, required=True)
        parser.add_argument("--output", type=Path, required=True)

        parser = command("report", self._report, ".reporting.summary")
        parser.add_argument("--kind", choices=("job", "command"), default="job")
        parser.add_argument("--output", type=Path, required=True)
        parser.add_argument("--job-status", default="local")

        parser = command("release", self._release, ".publication.release.operation")
        parser.add_argument("--repo", required=True)
        parser.add_argument("--run", type=int, required=True)
        parser.add_argument("--attempt", type=int, required=True)
        parser.add_argument("--revision", required=True)
        parser.add_argument("--tag", required=True)
        parser.add_argument("--output", type=Path, required=True)
        parser.add_argument("--draft", action="store_true")
        parser.add_argument("--notes", type=Path)

        parser = command("stage", self._stage, ".publication.release.stage")
        parser.add_argument(
            "--source",
            type=Path,
            required=True,
            help="Directory containing job.json or retained run.json",
        )
        parser.add_argument("--output", type=Path, required=True, help="New staging directory")
        parser.add_argument("--revision", required=True, help="Exact expected source commit")

        parser = command("cleanup", self._cleanup, ".repository.cleanup.operation")
        parser.add_argument("--repo", required=True, metavar="OWNER/REPO")
        parser.add_argument("--apply", action="store_true", help="Delete eligible remote branches.")
        parser.add_argument(
            "--branch",
            nargs=2,
            metavar=("NAME", "HEAD_SHA"),
            help="Select one reviewed topic branch, even if unmerged.",
        )

        parser = command("timing", self._timing, ".reporting.hosted")
        parser.add_argument("run_id", type=int)
        parser.add_argument("--repo", required=True, metavar="OWNER/REPO")
        parser.add_argument("--attempt", type=int)
        parser.add_argument("--output", type=Path)

        parser = command("merge", self._merge, ".repository.merge.operation")
        parser.add_argument("number", type=int)
        parser.add_argument("--repo", required=True, metavar="OWNER/REPO")
        parser.add_argument("--dry-run", action="store_true")

        command("remote", self._remote)
        command("check-route", self._check_route)
        return root_parser

    def _job(self, args: argparse.Namespace) -> int:
        return self.application.run_job(
            args.root,
            args.output or output_directory(root=args.root),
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
        if os.getenv("GITHUB_OUTPUT"):
            with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as file:
                file.write(
                    "pages_ready="
                    + (
                        "true"
                        if report["status"] == "success" and report["pages_state"] == "ready"
                        else "false"
                    )
                    + "\n"
                )
        if os.getenv("GITHUB_STEP_SUMMARY"):
            with Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a", encoding="utf-8") as file:
                file.write("## Publication storage result\n\n")
                file.write(f"Status: {report['status']} — Pages: {report['pages_state']}\n\n")
                file.write(
                    f"Publisher revision: {os.getenv('PUBLICATION_REVISION', 'unavailable')}\n\n"
                )
                for name, result in report["snapshots"].items():
                    file.write(f"- {name}: `{result['sha']}`\n")
                for artifact in report["artifacts"]:
                    file.write(f"- {artifact['name']}: {artifact['downloaded_bytes']} bytes\n")
                if report["pages_state"] == "disabled":
                    file.write(
                        "\nEnable Pages in repository Settings → Pages → Source: GitHub Actions. "
                        "Then request redeploy. No rebuild is needed.\n"
                    )
        return int(report["status"] != "success")

    def _partition(self, args: argparse.Namespace) -> int:
        self.application.partition_output(args.source, args.output)
        return 0

    def _report(self, args: argparse.Namespace) -> int:
        summary = os.getenv("GITHUB_STEP_SUMMARY")
        print(
            self.application.render_report(
                args.output,
                args.kind,
                job_status=args.job_status,
                github_summary=Path(summary) if summary else None,
            )
        )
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
        recorder = RunRecorder(Path("build/commands") / ("cleanup-" + uuid4().hex))
        start = perf_counter()
        report = {"repository": args.repo, "apply": args.apply, "branches": [], "errors": []}
        recorder.event("cleanup_started", repository=args.repo, apply=args.apply)
        try:
            target = tuple(args.branch) if args.branch else None
            report.update(
                self.application.cleanup(args.repo, recorder, apply=args.apply, target=target)
            )
        except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as exc:
            report["errors"].append(str(exc))
        report["duration_s"] = perf_counter() - start
        (recorder.output / "cleanup.json").write_text(
            json.dumps(report, indent=2) + "\n", encoding="utf-8"
        )
        recorder.event(
            "cleanup_finished", errors=len(report["errors"]), duration_s=report["duration_s"]
        )
        print(json.dumps(report, indent=2))
        return int(bool(report["errors"]))

    def _timing(self, args: argparse.Namespace) -> int:
        parser = args.parser
        if args.run_id < 1 or (args.attempt is not None and args.attempt < 1):
            parser.error("Run and attempt numbers must be positive.")
        try:
            report = self.application.read_timing(args.repo, args.run_id, args.attempt)
            output = (
                args.output
                or Path("build/timing") / f"hosted-{args.run_id}-{report['attempt']}.json"
            )
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        except (ValueError, KeyError, OSError, subprocess.CalledProcessError) as exc:
            parser.exit(1, f"Timing collection failed: {exc}\n")
        print(output)
        return 0

    def _merge(self, args: argparse.Namespace) -> int:
        parser = args.parser
        if args.number < 1:
            parser.error("PR number must be positive.")
        recorder = RunRecorder(Path("build/commands") / ("merge-" + uuid4().hex))
        start = perf_counter()
        evidence = {"repository": args.repo, "number": args.number, "dry_run": args.dry_run}
        recorder.event("merge_requested", **evidence)
        try:
            evidence.update(
                self.application.merge(args.repo, args.number, recorder, dry_run=args.dry_run)
            )
            evidence["status"] = "planned" if args.dry_run else "merged"
        except (ValueError, KeyError, OSError, subprocess.CalledProcessError) as exc:
            evidence.update(status="failed", error=str(exc))
        evidence["duration_s"] = perf_counter() - start
        (recorder.output / "merge.json").write_text(
            json.dumps(evidence, indent=2) + "\n", encoding="utf-8"
        )
        recorder.event("merge_finished", **evidence)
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
        args = self._parser(argv).parse_args(argv)
        return args.handler(args)


def main(argv: list[str] | None = None) -> int:
    """Run the local CLI."""
    return CLI(CIApplication()).run(sys.argv[1:] if argv is None else argv)
