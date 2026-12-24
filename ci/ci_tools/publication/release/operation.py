"""
---
kind: implementation
component: release
purpose: >-
  Prepare or draft a release from an exact successful MAIN build artifact. Verify the producer
  run, revision, wheel version and tag before staging retained outputs; create a draft only when
  explicitly requested.
context:
  architecture: ci/docs/architecture/publication.md
---
"""

import argparse
import json
import re
import subprocess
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
from ...storage.evidence import read_evidence
from ...storage.run_history import completed_build
from .stage import stage


def verify_run(repository: str, run_id: int, attempt: int, revision: str) -> dict:
    """Require the native CI workflow's successful MAIN build for this revision."""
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
    """Read the actual library wheel's distribution metadata."""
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
    """Resolve an existing lightweight or annotated tag to the verified commit."""
    obj = gh_json("api", f"repos/{repository}/git/ref/tags/{tag}")["object"]
    visited = set()
    while obj["type"] == "tag":
        if obj["sha"] in visited:
            raise ValueError("Circular tag reference")
        visited.add(obj["sha"])
        obj = gh_json("api", f"repos/{repository}/git/tags/{obj['sha']}")["object"]
    if obj["type"] != "commit" or obj["sha"] != revision:
        raise ValueError("Release tag does not identify the verified MAIN commit")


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
    """Download and verify the retained wheels; optionally create a draft release.

    No build, test, tag creation or public release is performed. A draft
    requires an existing verified tag and explicitly supplied release notes.
    """
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
        raise ValueError("Expected OWNER/REPO")
    if run_id < 1 or attempt < 1 or not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError("Expected positive run/attempt and full commit SHA")
    if not re.fullmatch(r"v[A-Za-z0-9][A-Za-z0-9._+-]*", tag):
        raise ValueError("Expected version tag vVERSION")
    if draft and (notes is None or not notes.is_file()):
        raise ValueError("Draft requires a release notes file")
    output.mkdir(parents=True, exist_ok=False)
    start = perf_counter()
    report = {
        "repository": repository,
        "run_id": run_id,
        "attempt": attempt,
        "revision": revision,
        "tag": tag,
        "status": "failed",
    }
    try:
        verify_run(repository, run_id, attempt, revision)
        artifact = f"build-evidence-{run_id}-{attempt}"
        report["artifact"] = artifact
        with TemporaryDirectory() as directory:
            download = Path(directory)
            # Read new disjoint artifacts, retaining compatibility with older runs.
            if find_artifact(repository, run_id, f"build-report-{run_id}-{attempt}") is not None:
                report["artifacts"] = [
                    download_group(repository, run_id, attempt, group, download)
                    for group in ("report", "products")
                ]
                report["artifact"] = ", ".join(item["name"] for item in report["artifacts"])
            else:
                subprocess.run(
                    [
                        "gh",
                        "run",
                        "download",
                        str(run_id),
                        "--repo",
                        repository,
                        "--name",
                        artifact,
                        "--dir",
                        str(download),
                    ],
                    check=True,
                    capture_output=True,
                    text=True,
                )
            source = evidence_root(download, "build")
            evidence_name, _, metadata = read_evidence(source)
            if evidence_name == "job.json" and (
                metadata.get("repository") != repository or metadata.get("ref") != "refs/heads/main"
            ):
                raise ValueError("Job evidence does not identify MAIN")
            if metadata["run_id"] != str(run_id) or metadata["run_attempt"] != str(attempt):
                raise ValueError("Downloaded build evidence does not match run/attempt")
            staged = output / "staged"
            evidence = stage(source, staged, revision)
        if tag != "v" + library_version(staged):
            raise ValueError("Release tag must match the built library version")
        report["wheels"] = evidence["wheels"]
        report["status"] = "prepared"
        if draft:
            verify_tag(repository, tag, revision)
            assets = [str(staged / name) for name in evidence["wheels"]]
            assets += [str(staged / evidence_name), str(staged / "stage.json")]
            if evidence_name == "job.json":
                assets.append(str(staged / "manifest.json"))
            response = subprocess.run(
                [
                    "gh",
                    "release",
                    "create",
                    tag,
                    "--repo",
                    repository,
                    "--verify-tag",
                    "--draft",
                    "--notes-file",
                    str(notes),
                    *assets,
                ],
                check=True,
                capture_output=True,
                text=True,
            )
            report["release_url"] = response.stdout.strip()
            report["status"] = "draft"
    except (OSError, ValueError, KeyError, BadZipFile, subprocess.CalledProcessError) as exc:
        report["status"] = "failed"
        report["error"] = str(exc)
    finally:
        report["duration_s"] = perf_counter() - start
        (output / "release.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def release_cli(argv: list[str]) -> int:
    """Prepare a named version from retained MAIN evidence; draft only on request."""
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
