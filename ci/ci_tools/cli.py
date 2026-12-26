"""
---
kind: implementation
component: cli
purpose: "Select the requested CI or repository operation and delegate to its owning CLI. Import operation modules only when selected; reject unknown commands through argparse."
context:
  architecture: ci/docs/architecture/execution.md
  requirements: ci/docs/design/cli.yml
---
"""

import argparse
import os
import sys


def main() -> int:
    """Dispatch the requested job or repository operation.

    Implements cli-01.
    """
    command = sys.argv[1:2]
    if command == ["job"]:
        from .execution.job import job_cli

        return job_cli(sys.argv[2:])
    if command == ["context"]:
        from .documentation.context import context_cli

        return context_cli(sys.argv[2:])
    if command == ["hosted-publication"]:
        from .publication.hosted_publication import hosted_cli

        return hosted_cli(sys.argv[2:])
    if command == ["partition"]:
        from .storage.partition import partition_cli

        return partition_cli(sys.argv[2:])
    if command == ["report"]:
        from .reporting.summary import report_cli

        return report_cli(sys.argv[2:])
    if command == ["remote"]:
        from .commands.dispatcher import main as remote_main

        return remote_main()
    if command == ["release"]:
        from .publication.release.operation import release_cli

        return release_cli(sys.argv[2:])
    if command == ["stage"]:
        from .publication.release.stage import stage_cli

        return stage_cli(sys.argv[2:])
    if command == ["cleanup"]:
        from .repository.cleanup.operation import cleanup_cli

        return cleanup_cli(sys.argv[2:])
    if command == ["timing"]:
        from .reporting.hosted import timing_cli

        return timing_cli(sys.argv[2:])
    if command == ["merge"]:
        from .repository.merge.operation import merge_cli

        return merge_cli(sys.argv[2:])
    if command == ["check-route"]:
        from .repository.merge.policy import merge_method

        try:
            print(
                merge_method(
                    os.environ["SOURCE"],
                    os.environ["TARGET"],
                    same_repository=os.environ["SAME_REPO"] == "true",
                )
            )
            return 0
        except (ValueError, KeyError) as exc:
            print(str(exc), file=sys.stderr)
            return 1
    parser = argparse.ArgumentParser(description="Execute a job or repository operation.")
    parser.add_argument(
        "command",
        choices=(
            "job",
            "context",
            "hosted-publication",
            "partition",
            "report",
            "remote",
            "release",
            "stage",
            "cleanup",
            "timing",
            "merge",
        ),
    )
    parser.parse_args(sys.argv[1:])
    return 2
