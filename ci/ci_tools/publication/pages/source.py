"""
---
kind: implementation
component: publication-source
purpose: "Check that the requested GitHub Actions run succeeded on the current source commit."
context:
  architecture: ci/docs/architecture/publication.md
---
"""

import re
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from typing import Self

from ...repository.github import gh_json
from ...storage.artifact_download import download_group
from ...storage.run_history import completed_build
from .policy import Publication
from .stage import stage_publication


def verify_source(
    repository: str,
    run: int,
    attempt: int,
    request: Publication,
    *,
    source: Path | None = None,
    transfers: list[dict] | None = None,
) -> tuple[str, int]:
    """Check the run against the current branch or open PR and return the commit SHA."""
    request.artifact_names(run, attempt)
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
        raise ValueError("Expected OWNER/REPO")
    base = f"repos/{repository}"
    producer = gh_json("api", f"{base}/actions/runs/{run}/attempts/{attempt}")
    if producer["id"] != run or producer["run_attempt"] != attempt:
        raise ValueError("Expected exact successful CI producer")
    producer = completed_build(
        repository, producer, api=gh_json, source=source, transfers=transfers
    )
    if not (
        producer["id"] == run
        and producer["run_attempt"] == attempt
        and producer["status"] == "completed"
        and producer["conclusion"] == "success"
        and producer["path"] == ".github/workflows/ci.yml"
        and producer["repository"]["full_name"] == repository
        and producer["head_repository"]["full_name"] == repository
    ):
        raise ValueError("Expected exact successful CI producer")
    if request.environment == "test":
        pr = gh_json("api", f"{base}/pulls/{request.pr}")
        if not (
            producer["event"] == "pull_request"
            and any(p["number"] == request.pr for p in producer["pull_requests"])
            and pr["number"] == request.pr
            and pr["state"] == "open"
            and pr["base"]["ref"] == "dev"
            and pr["base"]["repo"]["full_name"] == repository
            and pr["head"]["repo"]["full_name"] == repository
            and pr["head"]["sha"] == producer["head_sha"]
        ):
            raise ValueError("Expected current same-repository TEST candidate")
        revision = pr["merge_commit_sha"]
    else:
        if (
            producer["event"] not in ("push", "workflow_dispatch")
            or producer["head_branch"] != request.environment
            or producer.get("requested_pr")
        ):
            raise ValueError("Expected integrated permanent branch")
        ref = gh_json("api", f"{base}/git/ref/heads/{request.environment}")
        revision = ref["object"]["sha"]
        if revision != producer["head_sha"]:
            raise ValueError("Permanent producer is stale")
    if not isinstance(revision, str) or not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError("Missing source revision")
    run_number = producer["run_number"]
    if type(run_number) is not int or run_number < 1:
        raise ValueError("Invalid native run number")
    return revision, run_number


@dataclass(frozen=True)
class PagesCandidate:
    """A website request tied to a checked commit and native run number."""

    repository: str
    run: int
    attempt: int
    request: Publication
    source: Path
    revision: str
    run_number: int

    @classmethod
    def read(
        cls,
        repository: str,
        run: int,
        attempt: int,
        request: Publication,
        source: Path,
        *,
        transfers: list[dict] | None = None,
    ) -> Self:
        """Check the current source for the requested run."""
        revision, number = verify_source(
            repository, run, attempt, request, source=source, transfers=transfers
        )
        return cls(repository, run, attempt, request, source, revision, number)

    def stage(self, destination: Path) -> dict:
        """Copy the checked run's website files into a new directory."""
        return stage_publication(
            self.source,
            destination,
            self.request,
            repository=self.repository,
            run=self.run,
            attempt=self.attempt,
            revision=self.revision,
            run_number=self.run_number,
        )

    def verify(self) -> None:
        """Refuse publication if the source changed after it was checked."""
        current = verify_source(
            self.repository, self.run, self.attempt, self.request, source=self.source
        )
        if current != (self.revision, self.run_number):
            raise ValueError("Source changed before publication")


def prepare_publication(
    repository: str, run: int, attempt: int, request: Publication, destination: Path
) -> dict:
    """Download the required artifacts, check them and prepare the website folder.

    Do not push or deploy here. Check the source commit again before pushing,
    because the branch or PR may change after these files are prepared.
    """
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    start = perf_counter()
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent) as directory:
        root = Path(directory)
        source = root / "source"
        source.mkdir()
        transfers = []
        checked = PagesCandidate.read(
            repository, run, attempt, request, source, transfers=transfers
        )
        for group in request.groups:
            if group == "report" and transfers:
                continue
            transfers.append(download_group(repository, run, attempt, group, source))
        candidate = root / "publication"
        public = checked.stage(candidate)
        checked.verify()
        candidate.rename(destination)
    return {"publication": public, "artifacts": transfers, "duration_s": perf_counter() - start}
