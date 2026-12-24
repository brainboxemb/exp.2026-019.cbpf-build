"""
---
kind: implementation
component: hosted-publication
purpose: >-
  Coordinate trusted hosted publication. Verify the producer and current source, read retained
  build evidence and update the selected snapshots. Publication and redeployment consume
  existing outputs; neither runs a new build.
context:
  architecture: ci/docs/architecture/publication.md
  requirements: ci/docs/requirements/hosted-publication.yml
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
from zipfile import BadZipFile

from ..documentation.header import module_purpose
from ..repository.github import gh_json
from ..storage.build_output import collect_output, target_branch
from ..storage.evidence import read_evidence
from ..storage.run_history import build_record, read_attempt_evidence, read_run
from ..storage.run_record import native_record
from ..storage.snapshot.build import apply_build_output
from ..storage.snapshot.context import apply_context
from ..storage.snapshot.git import export_pages, update_snapshot
from .pages.policy import Publication
from .pages.snapshot import apply_pages
from .pages.source import verify_source
from .pages.stage import stage_publication


def select_publication(producer: dict, metadata: dict, *, explicit: bool) -> Publication | None:
    """Normal PRs never publish; explicit requests may select recorded TEST intent."""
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
    """Store build/context output or publish Pages independently.

    Implements hosted-publication-01.

    Implements hosted-publication-05.
    Implements hosted-publication-06.

    Normal storage uses the local output and observed execution step outcome.
    Earlier retained runs can still be recovered using native job evidence.
    Exact recovery stores only build output. Pages never rewrites build or doc refs.
    Recheck source identity before each leased update.
    """
    if operation not in ("basic", "store", "publish") or (within_run and operation != "basic"):
        raise ValueError("Invalid publication operation")
    if (local_source is None) != (build_outcome is None) or (
        local_source is not None and not within_run
    ):
        raise ValueError("Local storage requires a current execution outcome")
    output.mkdir(parents=True, exist_ok=False)
    report = {
        "repository": repository,
        "run_id": run,
        "attempt": attempt,
        "artifacts": [],
        "snapshots": {},
        "pages_state": "not requested",
        "status": "failed",
        "publisher_revision": os.getenv("PUBLICATION_REVISION"),
    }
    start = perf_counter()
    remote = f"https://github.com/{repository}.git"

    def update(branch, mutation, **kwargs):
        begin = perf_counter()
        sha = update_snapshot(remote, branch, mutation, **kwargs)
        report["snapshots"][branch] = {"sha": sha, "duration_s": perf_counter() - begin}

    try:
        with TemporaryDirectory() as directory:
            source = local_source if local_source is not None else Path(directory) / "source"
            if local_source is None:
                source.mkdir()
            producer = read_run(
                repository,
                run,
                attempt,
                build_job=within_run,
                build_outcome=build_outcome,
                source=source,
                transfers=report["artifacts"] if local_source is None else None,
            )
            if local_source is None:
                preloaded = report["artifacts"][0] if report["artifacts"] else None
                transfer, record, evidence_error = read_attempt_evidence(
                    source, producer, repository, transfer=preloaded
                )
                if transfer is not None and preloaded is None:
                    report["artifacts"].append(transfer)
            else:
                evidence_error = None
                try:
                    build = build_record(source, producer, repository)
                    if build is not None and (build.get("exit_code") == 0) != (
                        producer["conclusion"] == "success"
                    ):
                        raise ValueError("Local build outcome mismatch")
                    record = native_record(producer, repository, build)
                except (OSError, ValueError, KeyError, TypeError) as exc:
                    evidence_error = str(exc)
                    record = native_record(producer, repository, evidence_invalid=True)
            target = target_branch(repository, producer, record)
            record["target"] = target
            collect_output(
                repository,
                producer,
                source,
                record,
                report["artifacts"],
                local=local_source is not None,
            )

            def verify_target():
                if target_branch(repository, producer, record) != target:
                    raise ValueError("Build target changed before update")

            if operation != "publish":
                update(
                    target,
                    lambda root: apply_build_output(root, source, record),
                    verify=verify_target,
                )
            if evidence_error is not None or record["output_errors"] or record["missing_files"]:
                raise ValueError(
                    evidence_error
                    or "; ".join(record["output_errors"])
                    or "Missing retained files: " + ", ".join(record["missing_files"])
                )
            build = record["build"]
            if operation == "basic":
                if (
                    build is not None
                    and producer["conclusion"] == "success"
                    and producer["event"] in ("push", "workflow_dispatch")
                    and json.loads((source / "manifest.json").read_text(encoding="utf-8")).get(
                        "context_files"
                    )
                ):
                    branch = target.removeprefix("build/")
                    pr = None
                    if branch.startswith("pr-"):
                        pr = int(branch.removeprefix("pr-"))
                        if (
                            producer["event"] != "workflow_dispatch"
                            or producer.get("requested_pr") != pr
                        ):
                            raise ValueError(
                                "PR context requires a trusted explicit source request"
                            )
                    update(
                        f"doc/{branch}",
                        lambda root: apply_context(
                            root,
                            source,
                            repository=repository,
                            branch=branch,
                            revision=producer["head_sha"],
                            run=run,
                            attempt=attempt,
                            run_number=producer["run_number"],
                            source_branch=producer["head_branch"],
                            pr=pr,
                        ),
                        verify=verify_target,
                        **({"repository": repository} if pr is not None else {}),
                    )
            elif operation == "publish":
                metadata = read_evidence(source)[2] if build is not None else {}
                request = select_publication(producer, metadata, explicit=True)
                if request is None:
                    raise ValueError("Run has no eligible recorded Pages publication target")
                identity = verify_source(repository, run, attempt, request, source=source)
                revision, number = identity
                staged = Path(directory) / "publication"
                report["publication"] = stage_publication(
                    source,
                    staged,
                    request,
                    repository=repository,
                    run=run,
                    attempt=attempt,
                    revision=revision,
                    run_number=number,
                )

                def verify():
                    if verify_source(repository, run, attempt, request, source=source) != identity:
                        raise ValueError("Source changed before snapshot update")

                enabled = _pages_enabled(repository)
                update(
                    "gh-pages",
                    lambda root: apply_pages(root, staged, request),
                    verify=verify,
                    export_to=output / "site" if enabled else None,
                )
                report["pages_state"] = "ready" if enabled else "disabled"
        report["status"] = "success"
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        BadZipFile,
        subprocess.CalledProcessError,
    ) as exc:
        report["error"] = str(exc)
    finally:
        report["duration_s"] = perf_counter() - start
        (output / "publication.json").write_text(
            json.dumps(report, indent=2) + "\n", encoding="utf-8"
        )
    return report


def redeploy(repository: str, output: Path) -> dict:
    """Export the latest already committed Pages snapshot, without a build."""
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
    """Consume only trusted native event identities; no shell or build input.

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
