"""
---
kind: implementation
component: hosted-publication
purpose: >-
  Publish or redeploy the website from saved build files on explicit request.
  Send build storage commands to storage/hosted.py.
context:
  architecture: ci/docs/architecture/publication.md
  requirements: ci/docs/design/hosted-publication.yml
---
"""

import argparse
import json
import os
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from ..documentation.header import module_purpose
from ..repository.github import gh_json
from ..storage.evidence import RetainedReport
from ..storage.hosted import (
    BuildAttempt,
    attempt_report,
    record_snapshot,
    store_run,
)
from ..storage.snapshot.git import export_pages
from .pages.policy import Publication
from .pages.snapshot import apply_pages
from .pages.source import PagesCandidate


def select_publication(producer: dict, metadata: dict, *, explicit: bool) -> Publication | None:
    """Choose the website environment; PRs need an explicit TEST publication request."""
    if producer["conclusion"] != "success":
        return None
    profile = metadata.get("publication_policy")
    environment = metadata.get("publication_environment")
    if producer["event"] == "pull_request":
        if not explicit or environment != "test" or profile in (None, "none"):
            return None
        match = re.fullmatch(r"refs/pull/([1-9][0-9]*)/merge", metadata.get("ref", ""))
        if match is None:
            raise ValueError("Missing TEST candidate identity")
        return Publication("test", profile, int(match.group(1)))
    branch = producer["head_branch"]
    if branch not in ("main", "dev") or not profile or profile == "none":
        return None
    if environment != branch:
        raise ValueError("Publication environment differs from integrated branch")
    return Publication(branch, profile)


def _pages_enabled(repository: str) -> bool:
    info = gh_json("api", f"repos/{repository}")
    if info["full_name"] != repository:
        raise ValueError("Repository identity mismatch")
    return info["has_pages"] is True


class PagesPublication:
    """Publish one saved run without updating build or documentation branches."""

    def __init__(self, repository: str, run: int, attempt: int, output: Path) -> None:
        self.repository = repository
        self.run_id = run
        self.attempt = attempt
        self.output = output

    def run(self) -> dict:
        """Check the saved files and update gh-pages only on success.

        Implements hosted-publication-03.
        """
        with (
            attempt_report(self.repository, self.run_id, self.attempt, self.output) as report,
            TemporaryDirectory() as directory,
        ):
            root = Path(directory)
            build = BuildAttempt.read(
                self.repository, self.run_id, self.attempt, root / "source", report["artifacts"]
            )
            build.require_complete()
            metadata = (
                RetainedReport.read(build.source).metadata
                if build.record["build"] is not None
                else {}
            )
            request = select_publication(build.producer, metadata, explicit=True)
            if request is None:
                raise ValueError("Run has no eligible recorded Pages publication target")
            candidate = PagesCandidate.read(
                self.repository, self.run_id, self.attempt, request, build.source
            )
            staged = root / "publication"
            report["publication"] = candidate.stage(staged)
            enabled = _pages_enabled(self.repository)
            record_snapshot(
                report,
                "gh-pages",
                lambda root: apply_pages(root, staged, candidate.request),
                verify=candidate.verify,
                export_to=self.output / "site" if enabled else None,
            )
            report["pages_state"] = "ready" if enabled else "disabled"
        return report


def publish_run(repository: str, run: int, attempt: int, output: Path) -> dict:
    """Publish the requested saved run."""
    return PagesPublication(repository, run, attempt, output).run()


def process_run(
    repository: str,
    run: int,
    attempt: int,
    output: Path,
    *,
    operation: str = "basic",
    within_run: bool = False,
    local_source: Path | None = None,
    build_outcome: str | None = None,
) -> dict:
    """Run the requested build storage or website publication command."""
    if operation == "publish":
        if within_run:
            raise ValueError("Invalid publication operation")
        if local_source is not None or build_outcome is not None:
            raise ValueError("Local storage requires a current execution outcome")
        return publish_run(repository, run, attempt, output)
    return store_run(
        repository,
        run,
        attempt,
        output,
        operation=operation,
        within_run=within_run,
        local_source=local_source,
        build_outcome=build_outcome,
    )


def redeploy(repository: str, output: Path) -> dict:
    """Copy the website files from gh-pages without starting a build."""
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
        raise ValueError("Expected OWNER/REPO")
    output.mkdir(parents=True, exist_ok=False)
    report = {
        "repository": repository,
        "status": "failed",
        "pages_state": "not requested",
        "snapshots": {},
        "artifacts": [],
    }
    start = perf_counter()
    try:
        if not _pages_enabled(repository):
            raise ValueError("Enable GitHub Pages with GitHub Actions as source first")
        sha = export_pages(f"https://github.com/{repository}.git", output / "site")
        report["snapshots"]["gh-pages"] = {"sha": sha}
        report.update(status="success", pages_state="ready")
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as exc:
        report["error"] = str(exc)
    finally:
        report["duration_s"] = perf_counter() - start
        (output / "publication.json").write_text(
            json.dumps(report, indent=2) + "\n", encoding="utf-8"
        )
    return report


def hosted_cli(argv: list[str]) -> int:
    """Read and check the GitHub event before accepting the publication request.

    Implements hosted-publication-03.
    """
    parser = argparse.ArgumentParser(description=module_purpose(__doc__))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--basic", action="store_true", help="Store output from the current trusted CI run."
    )
    parser.add_argument(
        "--local-source", type=Path, help="Store the current runner output directly."
    )
    args = parser.parse_args(argv)
    if args.local_source is not None and not args.basic:
        parser.error("--local-source requires --basic")
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
    repository = event["repository"]["full_name"]
    kind = os.environ["GITHUB_EVENT_NAME"]
    ref = os.environ["GITHUB_REF"]
    if args.basic:
        if not (
            (ref == "refs/heads/commands" and kind == "workflow_dispatch")
            or (ref == "refs/heads/main" and kind in ("push", "workflow_dispatch"))
        ):
            raise ValueError("Basic storage requires the trusted CI controller")
        report = process_run(
            repository,
            int(os.environ["GITHUB_RUN_ID"]),
            int(os.environ["GITHUB_RUN_ATTEMPT"]),
            args.output,
            operation="basic",
            within_run=True,
            local_source=args.local_source,
            build_outcome=os.environ["BUILD_OUTCOME"] if args.local_source is not None else None,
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
            report = redeploy(repository, args.output)
        elif inputs["operation"] == "publish":
            report = process_run(
                repository,
                int(inputs["run"]),
                int(inputs["attempt"]),
                args.output,
                operation="publish",
            )
        else:
            raise ValueError("Unknown publication operation")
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
