"""
---
kind: implementation
component: stage
purpose: >-
  Copy verified wheels and evidence from a trusted successful full build into a fresh staging
  directory. Refuse mismatched revisions, dirty sources or inconsistent manifests; never
  rebuild.
context:
  architecture: ci/docs/architecture/publication.md
---
"""

import argparse
import json
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from ...documentation.header import module_purpose
from ...storage.artifacts import wheel_manifest
from ...storage.evidence import MAIN_REQUEST_FILES, read_evidence, verify_manifest
from ...storage.run_record import LEGACY_TASKS, compact_job


def stage(source: Path, destination: Path, revision: str) -> dict:
    """Copy the exact successful full-build output; never invoke a build tool.

    The caller chooses a trusted run artifact. The manifest detects accidental
    changes, not malicious replacement of both report and artifact.
    """
    start = perf_counter()
    evidence_name, report, metadata = read_evidence(source)
    native = evidence_name == "job.json"
    if metadata["revision"] != revision or metadata.get("source_state") != "clean":
        raise ValueError("Source revision differs or build did not start from a clean checkout")
    files = wheel_manifest(source)
    if native:
        compact_job(report)
        manifest = verify_manifest(source, evidence_name, report, metadata, successful=True)
        if (
            report["exit_code"] != 0
            or report.get("request_file") not in MAIN_REQUEST_FILES
            or files
            != {
                key: value
                for key, value in manifest["files"].items()
                if key.startswith("products/") and key.endswith(".whl")
            }
        ):
            raise ValueError("A successful full job and matching wheel inventory are required")
    else:
        expected = list(LEGACY_TASKS)
        if report["passed"] is not True or report["plan"]["tasks"] != expected:
            raise ValueError("A successful full build is required")
        if [(r["task"], r["status"], r["exit_code"]) for r in report["results"]] != [
            (task, "passed", 0) for task in expected
        ]:
            raise ValueError("Full successful task results are required")
        if files != report.get("wheels"):
            raise ValueError("Wheel manifest differs from build evidence")
    parents = {Path(name).parent.as_posix() for name in files}
    if len(files) != 2 or parents not in (
        {"wheels/ci", "wheels/library"},
        {"products/ci", "products/library"},
    ):
        raise ValueError("Exactly one wheel per package is required")

    if destination.exists():
        raise FileExistsError(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    # Construct and verify the destination before exposing it as staged output.
    with TemporaryDirectory(dir=destination.parent) as temp:
        candidate = Path(temp) / "staged"
        for name in files:
            target = candidate / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source / name, target)
        if wheel_manifest(candidate) != files:
            raise ValueError("Copied wheel verification failed")
        shutil.copyfile(source / evidence_name, candidate / evidence_name)
        if native:
            shutil.copyfile(source / "manifest.json", candidate / "manifest.json")
        evidence = {
            "revision": revision,
            "producer": metadata,
            "wheels": files,
            "duration_s": perf_counter() - start,
            "action": "reuse-existing-wheels",
        }
        (candidate / "stage.json").write_text(
            json.dumps(evidence, indent=2) + "\n", encoding="utf-8"
        )
        candidate.rename(destination)
    return evidence


def stage_cli(argv: list[str]) -> int:
    """Stage retained output for a named revision without running a rebuild."""
    parser = argparse.ArgumentParser(
        description=module_purpose(__doc__), prog="python -m ci stage"
    )
    parser.add_argument(
        "--source",
        type=Path,
        required=True,
        help="Directory containing job.json or retained run.json",
    )
    parser.add_argument("--output", type=Path, required=True, help="New staging directory")
    parser.add_argument("--revision", required=True, help="Exact expected source commit")
    args = parser.parse_args(argv)
    try:
        evidence = stage(args.source, args.output, args.revision)
    except (OSError, KeyError, ValueError) as exc:
        parser.exit(1, f"Staging failed: {exc}\n")
    print(json.dumps(evidence, indent=2))
    return 0
