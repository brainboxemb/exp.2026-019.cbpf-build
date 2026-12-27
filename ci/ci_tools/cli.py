"""
---
kind: implementation
component: cli
purpose: >-
  Read the first command-line argument, import the matching command module and run it.
  Let argparse report unknown commands.
context:
  architecture: ci/docs/architecture/execution.md
  requirements: ci/docs/design/cli.yml
---
"""

import argparse
import os
import sys
from importlib import import_module

# Import only the selected command. The GitHub listener must not need YAML.
_COMMANDS = {
    "job": (".execution.job", "job_cli"),
    "context": (".documentation.context", "context_cli"),
    "hosted-publication": (".publication.hosted_publication", "hosted_cli"),
    "partition": (".storage.partition", "partition_cli"),
    "report": (".reporting.summary", "report_cli"),
    "release": (".publication.release.operation", "release_cli"),
    "stage": (".publication.release.stage", "stage_cli"),
    "cleanup": (".repository.cleanup.operation", "cleanup_cli"),
    "timing": (".reporting.hosted", "timing_cli"),
    "merge": (".repository.merge.operation", "merge_cli"),
}


def _check_route() -> int:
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


def main() -> int:
    """Run the requested subcommand and return its exit code.

    Implements cli-01.
    """
    parser = argparse.ArgumentParser(description="Execute a job or repository operation.")
    parser.add_argument("command", choices=(*_COMMANDS, "remote", "check-route"))
    command = parser.parse_args(sys.argv[1:2]).command
    # Forward the original remaining arguments, including --, to the command's parser.
    args = sys.argv[2:]
    if command in _COMMANDS:
        module, entry = _COMMANDS[command]
        return getattr(import_module(module, __package__), entry)(args)

    # These commands read the native event or environment, not CLI arguments.
    argparse.ArgumentParser(prog=f"{parser.prog} {command}").parse_args(args)
    if command == "remote":
        from .commands.dispatcher import main as remote_main

        return remote_main()
    return _check_route()
