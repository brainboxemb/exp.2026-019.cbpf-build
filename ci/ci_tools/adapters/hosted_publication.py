"""Trusted hosted publication: consume evidence, update snapshots, never rebuild.

---
kind: implementation
component: hosted-publication
purpose: "Trusted hosted publication: consume evidence, update snapshots, never rebuild."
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

from .artifact_download import download_group
from .github import gh_json
from .publication import stage_publication, read_evidence
from .publication_source import verify_source
from .run_history import read_attempt_evidence, read_run, sync_recent, write_run_record
from .snapshot import export_pages, update_snapshot
from .snapshot_content import apply_build, apply_context, apply_pages
from ..planning.publication import Publication
from ..planning.storage import run_branch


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


def process_run(repository: str, run: int, attempt: int, output: Path, *,
                explicit: bool = False) -> dict:
    """Store one native attempt and publish only its eligible recorded target.

    Implements hosted-publication-01.

    A single report download supplies history and publication. Storage writes
    use the same parentless snapshot adapter. A final source check runs before
    each permanent or Pages push. Record partial successes for recovery.
    """
    output.mkdir(parents=True, exist_ok=False)
    report = {"repository": repository, "run_id": run, "attempt": attempt,
              "artifacts": [], "snapshots": {}, "pages_state": "not requested",
              "status": "failed", "publisher_revision": os.getenv("PUBLICATION_REVISION")}
    start = perf_counter()
    remote = f"https://github.com/{repository}.git"

    def update(branch, mutation, **kwargs):
        begin = perf_counter()
        sha = update_snapshot(remote, branch, mutation, **kwargs)
        report["snapshots"][branch] = {"sha": sha, "duration_s": perf_counter() - begin}

    try:
        producer = read_run(repository, run, attempt)
        with TemporaryDirectory() as directory:
            source = Path(directory) / "source"
            source.mkdir()
            transfer, record, evidence_error = read_attempt_evidence(source, producer, repository)
            if transfer is not None:
                report["artifacts"].append(transfer)
            begin = perf_counter()
            sha = write_run_record(repository, record)
            report["snapshots"][run_branch(run, attempt)] = {"sha": sha, "duration_s": perf_counter() - begin}
            if evidence_error is not None:
                raise ValueError(evidence_error)
            build = record["build"]
            metadata = read_evidence(source)[2] if build is not None else {}
            request = select_publication(producer, metadata, explicit=explicit)
            context_ready = (
                build is not None and producer["conclusion"] == "success"
                and producer["event"] in ("push", "workflow_dispatch")
                and producer["head_branch"] in ("main", "dev")
                and bool(json.loads((source / "manifest.json").read_text(encoding="utf-8"))
                         .get("context_files"))
            )
            if context_ready:
                branch = producer["head_branch"]
                context_request = Publication(branch, "full")
                current = gh_json("api", f"repos/{repository}/git/ref/heads/{branch}")["object"]["sha"]
                if current != producer["head_sha"] and not explicit:
                    report["pages_state"] = "superseded"
                    report["status"] = "success"
                    return report
                context_identity = verify_source(repository, run, attempt, context_request)
                context_revision, context_number = context_identity
                report["artifacts"].append(download_group(repository, run, attempt, "context", source))

                def verify_context():
                    if verify_source(repository, run, attempt, context_request) != context_identity:
                        raise ValueError("Source changed before documentation update")

                update(f"doc/{branch}", lambda root: apply_context(
                    root, source, repository=repository, branch=branch, revision=context_revision,
                    run=run, attempt=attempt, run_number=context_number), verify=verify_context)
            if request is None:
                if explicit and not context_ready:
                    raise ValueError("Run has no eligible recorded publication target")
            else:
                # A superseded integrated run remains visible in history.
                # Do not download heavy output or overwrite current products.
                if request.environment != "test" and not explicit:
                    current = gh_json("api", f"repos/{repository}/git/ref/heads/{request.environment}")["object"]["sha"]
                    if current != producer["head_sha"]:
                        report["pages_state"] = "superseded"
                        report["status"] = "success"
                        return report
                identity = verify_source(repository, run, attempt, request)
                revision, number = identity
                for group in request.groups:
                    if group != "report":
                        report["artifacts"].append(download_group(repository, run, attempt, group, source))
                staged = Path(directory) / "publication"
                report["publication"] = stage_publication(
                    source, staged, request, repository=repository, run=run,
                    attempt=attempt, revision=revision, run_number=number)

                def verify():
                    if verify_source(repository, run, attempt, request) != identity:
                        raise ValueError("Source changed before snapshot update")

                if request.environment != "test":
                    update("build", lambda root: apply_build(root, staged, request), verify=verify)
                enabled = _pages_enabled(repository)
                update("gh-pages", lambda root: apply_pages(root, staged, request), verify=verify,
                       export_to=output / "site" if enabled else None)
                report["pages_state"] = "ready" if enabled else "disabled"
        report["status"] = "success"
    except (OSError, ValueError, KeyError, TypeError, BadZipFile, subprocess.CalledProcessError) as exc:
        report["error"] = str(exc)
    finally:
        report["duration_s"] = perf_counter() - start
        (output / "publication.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def redeploy(repository: str, output: Path) -> dict:
    """Export the latest already committed Pages snapshot, without a build."""
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
        raise ValueError("Expected OWNER/REPO")
    output.mkdir(parents=True, exist_ok=False)
    report = {"repository": repository, "status": "failed", "pages_state": "not requested",
              "snapshots": {}, "artifacts": []}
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
        (output / "publication.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def _sync_output(repository: str, output: Path) -> dict:
    output.mkdir(parents=True, exist_ok=False)
    report = sync_recent(repository)
    report["publisher_revision"] = os.getenv("PUBLICATION_REVISION")
    (output / "publication.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def hosted_cli(argv: list[str]) -> int:
    """Consume only trusted native event identities; no shell or build input.

    Implements hosted-publication-03.
    """
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n---\n", 1)[0])
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
    repository = event["repository"]["full_name"]
    kind = os.environ["GITHUB_EVENT_NAME"]
    if os.environ["GITHUB_REF"] != "refs/heads/main":
        raise ValueError("Publisher must execute the trusted MAIN listener")
    if kind == "workflow_run":
        producer = event["workflow_run"]
        if event["action"] != "completed" or producer["head_repository"]["full_name"] != repository:
            raise ValueError("Expected completed same-repository CI event")
        report = process_run(repository, producer["id"], producer["run_attempt"], args.output)
    elif kind == "schedule":
        report = _sync_output(repository, args.output)
    elif kind == "workflow_dispatch":
        if event["sender"]["id"] != event["repository"]["owner"]["id"]:
            raise ValueError("Only owner may request publication")
        inputs = event["inputs"]
        if inputs["operation"] == "redeploy":
            report = redeploy(repository, args.output)
        elif inputs["operation"] == "sync":
            report = _sync_output(repository, args.output)
        elif inputs["operation"] == "publish":
            report = process_run(repository, int(inputs["run"]), int(inputs["attempt"]),
                                 args.output, explicit=True)
        else:
            raise ValueError("Unknown publication operation")
    else:
        raise ValueError("Unsupported publisher event")
    print(json.dumps(report, indent=2))
    if os.getenv("GITHUB_OUTPUT"):
        with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as file:
            file.write("pages_ready=" + ("true" if report["status"] == "success"
                       and report["pages_state"] == "ready" else "false") + "\n")
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a", encoding="utf-8") as file:
            file.write("## Publication storage result\n\n")
            file.write(f"Status: {report['status']} — Pages: {report['pages_state']}\n\n")
            file.write(f"Publisher revision: {os.getenv('PUBLICATION_REVISION', 'unavailable')}\n\n")
            if report.get("operation") == "sync":
                file.write(f"Remaining unexamined candidates: {report['remaining']}\n\n")
            for name, result in report["snapshots"].items():
                file.write(f"- {name}: `{result['sha']}`\n")
            for artifact in report["artifacts"]:
                file.write(f"- {artifact['name']}: {artifact['downloaded_bytes']} bytes\n")
            if report["pages_state"] == "disabled":
                file.write("\nEnable Pages in repository Settings → Pages → Source: GitHub Actions. "
                           "Then request redeploy. No rebuild is needed.\n")
    return int(report["status"] != "success")
