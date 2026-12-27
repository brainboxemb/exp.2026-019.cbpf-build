"""
---
kind: implementation
component: release
purpose: >-
  Prepare release files from a specified successful MAIN run. Check its commit SHA,
  wheel version and Git tag. Create a draft GitHub release only on explicit request.
context:
  architecture: ci/docs/architecture/publication.md
---
"""

import argparse
import json
import re
import subprocess
from dataclasses import dataclass
from email.parser import BytesParser
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from zipfile import BadZipFile, ZipFile

from ...documentation.header import module_purpose
from ...reporting.layout import evidence_root
from ...repository.github import gh_json
from ...storage.artifact_download import download_group, find_artifact
from ...storage.artifacts import wheel_manifest
from ...storage.evidence import RetainedReport
from ...storage.run_history import completed_build
from .stage import stage


def verify_run(repository: str, run_id: int, attempt: int, revision: str) -> dict:
    """Check that CI successfully built the specified MAIN commit."""
    run = gh_json("api", f"repos/{repository}/actions/runs/{run_id}/attempts/{attempt}")
    if run["id"] != run_id or run["run_attempt"] != attempt:
        raise ValueError("Release requires the exact successful permanent MAIN CI run")
    run = completed_build(repository, run, api=gh_json)
    if not (
        run["id"] == run_id
        and run["run_attempt"] == attempt
        and run["head_sha"] == revision
        and run["head_branch"] == "main"
        and run["event"] in ("push", "workflow_dispatch")
        and run["status"] == "completed"
        and run["conclusion"] == "success"
        and run["path"] == ".github/workflows/ci.yml"
        and run["repository"]["full_name"] == repository
        and run["head_repository"]["full_name"] == repository
    ):
        raise ValueError("Release requires the exact successful permanent MAIN CI run")
    return run


def library_version(staged: Path) -> str:
    """Read the package name and version from the wheel's metadata."""
    (wheel,) = [
        staged / name for name in wheel_manifest(staged) if Path(name).parent.name == "library"
    ]
    with ZipFile(wheel) as archive:
        (name,) = [name for name in archive.namelist() if name.endswith(".dist-info/METADATA")]
        version = BytesParser().parsebytes(archive.read(name))["Version"]
    if not version:
        raise ValueError("Missing library wheel version")
    return version


def verify_tag(repository: str, tag: str, revision: str) -> None:
    """Find the commit SHA for an existing Git tag, including annotated tags."""
    obj = gh_json("api", f"repos/{repository}/git/ref/tags/{tag}")["object"]
    visited = set()
    while obj["type"] == "tag":
        if obj["sha"] in visited:
            raise ValueError("Circular tag reference")
        visited.add(obj["sha"])
        obj = gh_json("api", f"repos/{repository}/git/tags/{obj['sha']}")["object"]
    if obj["type"] != "commit" or obj["sha"] != revision:
        raise ValueError("Release tag does not identify the verified MAIN commit")


@dataclass(frozen=True)
class PreparedRelease:
    """Verified release files in their staging directory."""

    directory: Path
    evidence_name: str
    wheels: dict

    @property
    def assets(self) -> list[str]:
        """Return the files to attach to a draft release."""
        names = [*self.wheels, self.evidence_name, "stage.json"]
        if self.evidence_name == "job.json":
            names.append("manifest.json")
        return [str(self.directory / name) for name in names]


class ReleaseOperation:
    """Prepare a release from one successful MAIN attempt and optional draft notes."""

    def __init__(
        self,
        repository: str,
        run_id: int,
        attempt: int,
        revision: str,
        tag: str,
        output: Path,
        *,
        draft: bool = False,
        notes: Path | None = None,
    ) -> None:
        if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
            raise ValueError("Expected OWNER/REPO")
        if run_id < 1 or attempt < 1 or not re.fullmatch(r"[0-9a-f]{40}", revision):
            raise ValueError("Expected positive run/attempt and full commit SHA")
        if not re.fullmatch(r"v[A-Za-z0-9][A-Za-z0-9._+-]*", tag):
            raise ValueError("Expected version tag vVERSION")
        if draft and (notes is None or not notes.is_file()):
            raise ValueError("Draft requires a release notes file")
        self.repository = repository
        self.run_id = run_id
        self.attempt = attempt
        self.revision = revision
        self.tag = tag
        self.output = output
        self.draft = draft
        self.notes = notes

    def _download(self, destination: Path, report: dict) -> None:
        """Read the exact attempt's artifacts; older runs used one combined archive."""
        identity = f"{self.run_id}-{self.attempt}"
        artifact = f"build-evidence-{identity}"
        report["artifact"] = artifact
        if find_artifact(self.repository, self.run_id, f"build-report-{identity}") is not None:
            transfers = [
                download_group(self.repository, self.run_id, self.attempt, group, destination)
                for group in ("report", "products")
            ]
            report["artifacts"] = transfers
            report["artifact"] = ", ".join(item["name"] for item in transfers)
            return
        subprocess.run(
            [
                "gh",
                "run",
                "download",
                str(self.run_id),
                "--repo",
                self.repository,
                "--name",
                artifact,
                "--dir",
                str(destination),
            ],
            check=True,
            capture_output=True,
            text=True,
        )

    def _prepare(self, report: dict) -> PreparedRelease:
        """Check the run, stage its wheels and verify that the tag matches their version."""
        verify_run(self.repository, self.run_id, self.attempt, self.revision)
        with TemporaryDirectory() as directory:
            download = Path(directory)
            self._download(download, report)
            source = evidence_root(download, "build")
            retained = RetainedReport.read(source)
            metadata = retained.metadata
            if retained.native and (
                metadata.get("repository") != self.repository
                or metadata.get("ref") != "refs/heads/main"
            ):
                raise ValueError("Job evidence does not identify MAIN")
            if metadata["run_id"] != str(self.run_id) or metadata["run_attempt"] != str(
                self.attempt
            ):
                raise ValueError("Downloaded build evidence does not match run/attempt")
            staged = self.output / "staged"
            evidence = stage(source, staged, self.revision)
        if self.tag != "v" + library_version(staged):
            raise ValueError("Release tag must match the built library version")
        return PreparedRelease(staged, retained.name, evidence["wheels"])

    def _create_draft(self, prepared: PreparedRelease) -> str:
        """Check the existing tag before creating a draft with the staged files."""
        verify_tag(self.repository, self.tag, self.revision)
        response = subprocess.run(
            [
                "gh",
                "release",
                "create",
                self.tag,
                "--repo",
                self.repository,
                "--verify-tag",
                "--draft",
                "--notes-file",
                str(self.notes),
                *prepared.assets,
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        return response.stdout.strip()

    def run(self) -> dict:
        """Prepare the release and write release.json, including any errors.

        No build, test, tag creation or public release is performed.
        """
        self.output.mkdir(parents=True, exist_ok=False)
        start = perf_counter()
        report = {
            "repository": self.repository,
            "run_id": self.run_id,
            "attempt": self.attempt,
            "revision": self.revision,
            "tag": self.tag,
            "status": "failed",
        }
        try:
            prepared = self._prepare(report)
            report["wheels"] = prepared.wheels
            report["status"] = "prepared"
            if self.draft:
                report["release_url"] = self._create_draft(prepared)
                report["status"] = "draft"
        except (OSError, ValueError, KeyError, BadZipFile, subprocess.CalledProcessError) as exc:
            report["status"] = "failed"
            report["error"] = str(exc)
        finally:
            report["duration_s"] = perf_counter() - start
            (self.output / "release.json").write_text(
                json.dumps(report, indent=2) + "\n", encoding="utf-8"
            )
        return report


def release(
    repository: str,
    run_id: int,
    attempt: int,
    revision: str,
    tag: str,
    output: Path,
    *,
    draft: bool = False,
    notes: Path | None = None,
) -> dict:
    """Run a release operation for local and remote callers."""
    return ReleaseOperation(
        repository, run_id, attempt, revision, tag, output, draft=draft, notes=notes
    ).run()


def release_cli(argv: list[str]) -> int:
    """Prepare release files for the requested version; draft only when requested."""
    parser = argparse.ArgumentParser(
        description=module_purpose(__doc__), prog="python -m ci release"
    )
    parser.add_argument("--repo", required=True)
    parser.add_argument("--run", type=int, required=True)
    parser.add_argument("--attempt", type=int, required=True)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--tag", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--draft", action="store_true")
    parser.add_argument("--notes", type=Path)
    args = parser.parse_args(argv)
    try:
        report = release(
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
