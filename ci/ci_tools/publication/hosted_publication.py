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

import json
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from ..repository.github import gh_json
from ..storage.evidence import RetainedReport
from ..storage.hosted import BuildAttempt, attempt_report, record_snapshot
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
