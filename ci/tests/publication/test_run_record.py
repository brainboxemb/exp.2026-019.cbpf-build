"""
---
kind: tests
component: run-record
purpose: "Verify compact run metadata and preservation of failed native attempts."
tests:
  - ci/ci_tools/storage/run_record.py
  - ci/ci_tools/storage/run_history.py
  - ci/ci_tools/storage/evidence.py
context:
  architecture: ci/docs/architecture/publication.md
---
"""

# Supply native run metadata and retained reports with known hashes and outcomes.
# Check the saved run record, including failed or unavailable results, and reject
# inconsistent identity, invalid test counts or changed retained files.
# Simulated GitHub responses avoid remote calls.

import json
from pathlib import Path

import pytest

from ci.ci_tools.storage import run_history, run_record
from ci.ci_tools.storage.run_record import compact_build, native_record
from ci.ci_tools.storage.run_record import test_counts as parse_counts

REPO = "owner/repo"


def producer(**overrides):
    return {
        "id": 42,
        "run_attempt": 1,
        "run_number": 12,
        "status": "completed",
        "conclusion": "failure",
        "repository": {"full_name": REPO},
        "head_repository": {"full_name": REPO},
        "path": ".github/workflows/ci.yml",
        "event": "push",
        "head_sha": "a" * 40,
        "run_started_at": "2026-12-21T09:00:00Z",
        "updated_at": "2026-12-21T09:00:05Z",
        **overrides,
    }


def test_missing_report_does_not_invent_test_results(monkeypatch):
    """sys05-04: Retain the native failure and mark missing build evidence unavailable.

    Scenario:
    - Mock completed native run 42/1 with conclusion failure and no downloaded report.
    - Prepare the run record.
    - Expect native conclusion failure, build=None and build_evidence=unavailable.
    """
    monkeypatch.setattr(run_history, "read_run", lambda *args, **kwargs: producer())
    monkeypatch.setattr(run_history, "download_group", lambda *args, **kwargs: None)
    value = run_history.prepare_run(REPO, 42, 1)
    assert value["conclusion"] == "failure"
    assert value["build"] is None
    assert value["build_evidence"] == "unavailable"


def test_use_validated_build_without_another_download(monkeypatch):
    """Reuse already validated build evidence only for the matching native attempt.

    Scenario:
    - Mock successful native run 42/1, run number 12, at SHA a repeated 40 times. Supply an already
      validated publication with those identifiers and compact build data.
    - Prepare the record and expect the same build data with its revision; the download substitute
      must not be called.
    - Change publication attempt to 2 and expect ValueError about identity.
    """
    monkeypatch.setattr(
        run_history, "read_run", lambda *args, **kwargs: producer(conclusion="success")
    )

    def unexpected(*args, **kwargs):
        pytest.fail("No duplicate download")

    monkeypatch.setattr(run_history, "download_group", unexpected)
    build = {"tasks": [], "timing_s": {"total": 0.1}, "tests": None}
    public = {
        "repository": REPO,
        "run_id": 42,
        "attempt": 1,
        "run_number": 12,
        "revision": "a" * 40,
        "build": build,
    }
    assert run_history.prepare_run(REPO, 42, 1, prepared_publication=public)["build"] == {
        "revision": "a" * 40,
        **build,
    }
    public["attempt"] = 2
    with pytest.raises(ValueError, match="identify"):
        run_history.prepare_run(REPO, 42, 1, prepared_publication=public)


@pytest.mark.parametrize(
    "changes",
    [
        {"status": "in_progress"},
        {"updated_at": "2026-12-20T09:00:00Z"},
        {"run_attempt": 0},
        {"head_sha": "wrong"},
        {"path": "other"},
    ],
)
def test_invalid_native_record(changes):
    """Reject invalid native run identity and metadata.

    Scenario:
    - Start with completed native run metadata and vary status to in_progress, update time before
      start, attempt to 0, invalid SHA or workflow path.
    - Call native_record.
    - Expect ValueError for each invalid identity or metadata case.
    """
    with pytest.raises(ValueError):
        native_record(producer(**changes), REPO)


def test_compact_build_omits_raw_metadata():
    """Keep only recognized build evidence fields in the compact record.

    Scenario:
    - Supply failed ci-unit result with duration 0.5 and private reason, timing total=1.0 plus a
      private value, and raw metadata.
    - Compact the build.
    - Expect only task, status, duration, total timing and tests=None; no private fields.
    """
    data = {
        "results": [
            {
                "task": "ci-unit",
                "status": "failed",
                "duration_s": 0.5,
                "reason": "internal file path",
            }
        ],
        "timing_s": {"total": 1.0, "private": 3},
        "metadata": {"secret": "not for generated history"},
    }
    compact = compact_build(data, None)
    assert compact == {
        "tasks": [{"task": "ci-unit", "status": "failed", "duration_s": 0.5}],
        "timing_s": {"total": 1.0},
        "tests": None,
    }


def test_invalid_test_counts_rejected():
    """Reject invalid native test counts.

    Scenario:
    - Supply a native test suite with passed=-1 and all other counts zero.
    - Parse counts.
    - Expect ValueError.
    """
    with pytest.raises(ValueError):
        parse_counts(
            {
                "suites": [
                    {
                        "task": "ci-unit",
                        "evidence": "passed",
                        "counts": {"passed": -1, "failed": 0, "errors": 0, "skipped": 0},
                    }
                ]
            }
        )


def test_native_job_record_verifies_provenance_and_hash(tmp_path):
    """Retain aggregate job evidence, not invented individual task outcomes.

    Scenario:
    - Write native job.json for failed run 42/1 at SHA a repeated 40 times, workflow tests, exit
      code 7 and private parameter; write its manifest.
    - Read build_record against matching producer; expect exit code 7 and workflows, without
      synthetic tasks or raw parameters.
    - Change the duration after hashing and expect ValueError on rereading.
    """
    from ci.ci_tools.storage.manifest import write_manifest

    evidence = {
        "schema_version": 1,
        "engine": "woodpecker",
        "repository": REPO,
        "run_id": "42",
        "run_attempt": "1",
        "event": "push",
        "revision": "a" * 40,
        "workflows": ["tests"],
        "parameters": {"PRIVATE": "value"},
        "exit_code": 7,
        "passed": False,
        "duration_s": 0.3,
        "total_s": 0.4,
        "test_counts": None,
    }
    path = tmp_path / "job.json"
    path.write_text(json.dumps(evidence))
    write_manifest(tmp_path)
    result = run_history.build_record(tmp_path, producer(), REPO)
    assert result["exit_code"] == 7
    assert result["workflows"] == ["tests"]
    assert "tasks" not in result and "parameters" not in result
    path.write_text(json.dumps({**evidence, "duration_s": 0.2}))
    with pytest.raises(ValueError):
        run_history.build_record(tmp_path, producer(), REPO)


def test_run_record_native_identity_and_verified_job():
    """sys06-03: Retain native identity and distinguish verified results from unknown evidence.

    Scenario:
    - Supply native DEV metadata with created_at=2026-12-21T08:59:59Z and compact build listing
      tests.
    - Create native_record; expect DEV, exact creation timestamp, attempt URL, verified evidence
      and unchanged compact build.
    - Try combining a build with evidence_invalid=True and expect ValueError.
    """
    record = native_record(
        producer(head_branch="dev", created_at="2026-12-21T08:59:59Z"),
        REPO,
        {"workflows": ["tests"]},
    )
    assert record["head_branch"] == "dev"
    assert record["created_at"] == "2026-12-21T08:59:59Z"
    assert record["url"].endswith("/actions/runs/42/attempts/1")
    assert record["build_evidence"] == "verified"
    assert record["build"] == {"workflows": ["tests"]}
    with pytest.raises(ValueError):
        native_record(producer(), REPO, {}, evidence_invalid=True)


@pytest.mark.parametrize("conclusion", ["success", "failure", "cancelled"])
def test_trusted_controller_records_completed_build_not_workflow(monkeypatch, conclusion):
    """hosted-publication-05: Read native build conclusion while storage is still running.

    Scenario:
    - Mock a still-running commands controller at SHA b, with legacy title identifying source SHA
      a, feature/topic and PR 7. Return completed Build and test job 99 with success, failure or
      cancelled.
    - Read build_job=True and convert to native record.
    - Expect source SHA/branch/PR, separate controller SHA and build job ID, and the actual job
      conclusion.
    """
    controller = producer(
        event="workflow_dispatch",
        head_branch="commands",
        head_sha="b" * 40,
        status="in_progress",
        conclusion=None,
        display_title="CI source " + "a" * 40 + " feature/topic 7",
    )
    job = {
        "name": "Build and test",
        "id": 99,
        "run_id": 42,
        "run_attempt": 1,
        "status": "completed",
        "conclusion": conclusion,
        "completed_at": controller["updated_at"],
    }
    monkeypatch.setattr(
        run_history,
        "gh_json",
        lambda *args: {"jobs": [job], "total_count": 1} if "/jobs?" in args[-1] else controller,
    )
    native = run_history.read_run(REPO, 42, 1, build_job=True)
    record = native_record(native, REPO)
    assert record["head_sha"] == "a" * 40
    assert record["head_branch"] == "feature/topic"
    assert record["requested_pr"] == 7
    assert record["controller_sha"] == "b" * 40
    assert record["build_job_id"] == 99
    assert record["conclusion"] == conclusion


@pytest.mark.parametrize(
    "jobs",
    [
        [],
        [
            {
                "name": "Build and test",
                "status": "in_progress",
                "run_id": 42,
                "run_attempt": 1,
                "id": 99,
            }
        ],
    ],
)
def test_incomplete_build_cannot_publish(monkeypatch, jobs):
    """hosted-publication-05: A missing or unfinished build job is not completed evidence.

    Scenario:
    - Mock a running MAIN controller with no build job or an in-progress Build and test job.
    - Read native build-job evidence.
    - Expect ValueError rather than treating an incomplete job as completed.
    """
    controller = producer(head_branch="main", status="in_progress", conclusion=None)
    monkeypatch.setattr(
        run_history,
        "gh_json",
        lambda *args: (
            {"jobs": jobs, "total_count": len(jobs)} if "/jobs?" in args[-1] else controller
        ),
    )
    with pytest.raises(ValueError):
        run_history.read_run(REPO, 42, 1, build_job=True)


@pytest.mark.parametrize("native", [False, True])
@pytest.mark.parametrize("change", ["none", "schema", "producer", "outcome", "checksum"])
def test_shared_manifest_validation(tmp_path, native, change):
    """hosted-publication-04: Reject inconsistent manifest or report evidence for either schema.

    Scenario:
    - Create either job.json or legacy run.json, with successful metadata and manifest.
    - Read retained evidence, keeping manifest unchanged or corrupting schema, producer, outcome or
      report hash.
    - Expect the unchanged manifest to validate and each modified version to raise ValueError.
    """
    from ci.ci_tools.storage.evidence import RetainedReport
    from ci.ci_tools.storage.manifest import write_manifest

    name = "job.json" if native else "run.json"
    metadata = {"revision": "a" * 40, "repository": REPO}
    report = {**metadata, "passed": True} if native else {"metadata": metadata, "passed": True}
    (tmp_path / name).write_text(json.dumps(report))
    manifest = write_manifest(tmp_path)
    if change == "schema":
        manifest["schema_version"] = 99
    elif change == "producer":
        manifest["producer"] = {}
    elif change == "outcome":
        manifest["passed"] = False
    elif change == "checksum":
        manifest["files"][name]["sha256"] = "0" * 64
    (tmp_path / "manifest.json").write_text(json.dumps(manifest))
    retained = RetainedReport.read(tmp_path)
    if change == "none":
        assert retained.manifest(successful=True) == manifest
    else:
        with pytest.raises(ValueError):
            retained.manifest(successful=True)


def test_failed_evidence_is_valid_for_storage_not_publication(tmp_path):
    """hosted-publication-04: Preserve verified failure without authorizing publication.

    Scenario:
    - Create job.json with passed=false and a valid manifest.
    - Read retained report and validate without requiring success; expect the manifest.
    - Require successful evidence and expect ValueError.
    """
    from ci.ci_tools.storage.evidence import RetainedReport
    from ci.ci_tools.storage.manifest import write_manifest

    (tmp_path / "job.json").write_text(json.dumps({"passed": False}))
    manifest = write_manifest(tmp_path)
    retained = RetainedReport.read(tmp_path)
    assert retained.manifest() == manifest
    with pytest.raises(ValueError):
        retained.manifest(successful=True)


@pytest.mark.parametrize("outcome", ["success", "failure", "skipped"])
@pytest.mark.parametrize("live", [True, False])
@pytest.mark.parametrize("structured", [False, True])
def test_combined_job_preserves_execution_outcome(monkeypatch, tmp_path, outcome, live, structured):
    """hosted-publication-05: Storage cannot replace the actual build phase result.

    Scenario:
    - Mock a trusted controller with live or completed overall job, but a completed Execute
      selected job step whose outcome is success, failure or skipped. Resolve source identity from
      the legacy title or structured request.
    - Read native evidence; expect the step outcome, source SHA a, controller SHA b and job 99. A
      skipped execution maps to failure.
    - For a live failed execution, supply contradictory build_outcome=success and expect
      ValueError.
    """
    controller = producer(
        event="workflow_dispatch",
        head_branch="commands",
        head_sha="b" * 40,
        status="in_progress" if live else "completed",
        conclusion=None if live else "failure",
        display_title="CI source " + "a" * 40 + " feature/topic 7",
    )
    job = {
        "name": "Build and test",
        "id": 99,
        "run_id": 42,
        "run_attempt": 1,
        "status": "in_progress" if live else "completed",
        "conclusion": None if live else "failure",
        "completed_at": None if live else controller["updated_at"],
        "steps": [
            {
                "name": "Execute selected job",
                "status": "completed",
                "conclusion": outcome,
                "completed_at": controller["updated_at"],
            },
            {"name": "Store build and context"},
        ],
    }
    monkeypatch.setattr(
        run_history,
        "gh_json",
        lambda *args: {"jobs": [job], "total_count": 1} if "/jobs?" in args[-1] else controller,
    )
    options = {"build_job": True, "build_outcome": outcome} if live else {}
    if structured:
        controller["display_title"] = "CI — PR #7"
        write_request(tmp_path)
        options["source"] = tmp_path
        monkeypatch.setattr(run_record, "download_group", no_download)
    resolved = run_history.read_run(REPO, 42, 1, **options)
    assert resolved["execution_outcome"] == outcome
    record = native_record(resolved, REPO)
    assert record["head_sha"] == "a" * 40
    assert record["build_job_id"] == 99
    assert record["controller_sha"] == "b" * 40
    assert record["conclusion"] == ("failure" if outcome == "skipped" else outcome)
    if live and outcome == "failure":
        with pytest.raises(ValueError, match="outcome mismatch"):
            run_history.read_run(REPO, 42, 1, **{**options, "build_outcome": "success"})


def write_request(root: Path, **changes) -> None:
    path = root / "reports/request.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "repository": REPO,
                "run_id": 42,
                "attempt": 1,
                "controller_sha": "b" * 40,
                "head_sha": "a" * 40,
                "head_branch": "feature/topic",
                "requested_pr": 7,
                **changes,
            }
        )
    )


def no_download(*args, **kwargs):
    pytest.fail("Local or already retained request must not be downloaded")


@pytest.mark.parametrize("title", ["CI — PR #7", "CI — PR #999 — custom", "presentation changed"])
def test_source_request_is_independent_of_title(tmp_path, monkeypatch, title):
    """sys05-13: The visible title is not a source identity field.

    Scenario:
    - Write structured request for PR 7, source SHA a and controller SHA b at run 42/1.
    - Resolve source for three display titles: correct PR, different PR number, and arbitrary
      changed text.
    - Expect the structured SHA and PR 7 regardless of title; downloading is forbidden because the
      local request exists.
    """
    write_request(tmp_path)
    monkeypatch.setattr(run_record, "download_group", no_download)
    native = producer(
        event="workflow_dispatch",
        head_branch="commands",
        head_sha="b" * 40,
        display_title=title,
    )
    resolved = run_record.requested_source(native, REPO, source=tmp_path)
    assert resolved["head_sha"] == "a" * 40
    assert resolved["requested_pr"] == 7


@pytest.mark.parametrize(
    "changes",
    [
        {"repository": "other/repo"},
        {"run_id": 43},
        {"attempt": 2},
        {"controller_sha": "c" * 40},
        {"head_sha": "invalid"},
        {"head_branch": "commands"},
        {"requested_pr": 0},
        {"requested_pr": True},
    ],
)
def test_invalid_structured_request_is_refused(tmp_path, changes):
    """Reject structured source requests with invalid trusted identity.

    Scenario:
    - Write the trusted request with a mismatched repository, run, attempt or controller SHA,
      invalid source SHA, commands as source branch, or PR zero/boolean.
    - Resolve source for the commands controller.
    - Expect ValueError identifying the invalid trusted source request.
    """
    write_request(tmp_path, **changes)
    native = producer(
        event="workflow_dispatch",
        head_branch="commands",
        head_sha="b" * 40,
        display_title="CI — PR #7",
    )
    with pytest.raises(ValueError, match="Invalid trusted source request"):
        run_record.requested_source(native, REPO, source=tmp_path)


def test_recovery_reuses_one_report_download(tmp_path, monkeypatch):
    """Reuse the exact report download when resolving source identity and build evidence.

    Scenario:
    - Mock run 42/1 on commands and a report download that creates reports/request.json only.
    - Resolve source identity, then read AttemptEvidence using the same transfer.
    - Expect one report download, reused transfer, no validation error, source SHA a, and
      unavailable build evidence because no build report exists.
    """
    native = producer(
        event="workflow_dispatch",
        head_branch="commands",
        head_sha="b" * 40,
        display_title="CI — PR #7",
    )
    calls = []

    def download(repository, run, attempt, group, source):
        calls.append((repository, run, attempt, group))
        write_request(source)
        return {"name": "build-report-42-1", "downloaded_bytes": 100}

    monkeypatch.setattr(run_record, "download_group", download)
    monkeypatch.setattr(run_history, "download_group", no_download)
    transfers = []
    resolved = run_record.requested_source(native, REPO, source=tmp_path, transfers=transfers)
    evidence = run_history.AttemptEvidence.read(tmp_path, resolved, REPO, transfer=transfers[0])
    assert calls == [(REPO, 42, 1, "report")]
    assert evidence.transfer == transfers[0]
    assert evidence.error is None
    assert evidence.record["head_sha"] == "a" * 40
    assert evidence.record["build_evidence"] == "unavailable"


def test_main_build_outcome_is_independent_of_title():
    """Resolve the MAIN build outcome from native evidence rather than the run title.

    Scenario:
    - Mock MAIN run and Build and test job marked failed, with Execute selected job successful and
      Store build and context failed.
    - Resolve the completed build using that job listing.
    - Expect execution_outcome and build conclusion both success, despite the overall failure.
    """
    native = producer(head_branch="main", display_title="CI — MAIN", conclusion="failure")
    job = {
        "name": "Build and test",
        "id": 99,
        "run_id": 42,
        "run_attempt": 1,
        "status": "completed",
        "conclusion": "failure",
        "completed_at": native["updated_at"],
        "steps": [
            {
                "name": "Execute selected job",
                "conclusion": "success",
                "completed_at": native["updated_at"],
            },
            {"name": "Store build and context", "conclusion": "failure"},
        ],
    }
    resolved = run_history.completed_build(
        REPO, native, api=lambda *args: {"jobs": [job], "total_count": 1}
    )
    assert resolved["conclusion"] == "success"
    assert resolved["execution_outcome"] == "success"


@pytest.mark.parametrize("local", [False, True])
@pytest.mark.parametrize(
    "conclusion,outcome,code,verified",
    [
        ("success", "success", 7, False),
        ("failure", "failure", 0, False),
        ("success", "success", 0, True),
        ("failure", "failure", 7, True),
        ("success", None, 7, False),
        ("failure", None, 0, True),
    ],
)
def test_retained_job_outcome_validation(
    tmp_path, monkeypatch, conclusion, outcome, code, verified, local
):
    """hosted-publication-04, hosted-publication-05: Verify known execution outcomes.

    Scenario:
    - Write native job.json and manifest with exit code 0 or 7. Combine matching or contradictory
      native conclusion and execution outcome, including an unknown execution outcome.
    - Read local or transferred AttemptEvidence without downloading again.
    - Expect the native conclusion retained and verified/invalid according to the parameter table;
      verified data keeps its actual code, otherwise expect Build outcome mismatch and no build.
    """
    from ci.ci_tools.storage.manifest import write_manifest

    evidence = {
        "schema_version": 1,
        "engine": "woodpecker",
        "repository": REPO,
        "run_id": "42",
        "run_attempt": "1",
        "event": "push",
        "revision": "a" * 40,
        "workflows": ["tests"],
        "exit_code": code,
        "passed": code == 0,
    }
    (tmp_path / "job.json").write_text(json.dumps(evidence))
    write_manifest(tmp_path)
    native = producer(conclusion=conclusion, execution_outcome=outcome)
    monkeypatch.setattr(run_history, "download_group", no_download)
    transfer = None if local else {"name": "report"}
    checked = run_history.AttemptEvidence.read(
        tmp_path, native, REPO, local=local, transfer=transfer
    )
    record, error = checked.record, checked.error
    assert checked.transfer == transfer
    assert record["conclusion"] == conclusion
    assert record["build_evidence"] == ("verified" if verified else "invalid")
    if verified:
        assert error is None
        assert record["build"]["exit_code"] == code
    else:
        assert error == "Build outcome mismatch"
        assert record["build"] is None


@pytest.mark.parametrize(
    "recorded_path",
    [".ci/pr.yml", "job.pr.yml", "ci/jobs/pr.yml", "job.yml", "old/location/build.yml"],
)
def test_recorded_job_path_is_metadata(tmp_path, recorded_path):
    """hosted-publication-04: Keep a historical YAML filename without opening it.

    Scenario:
    - Write a failed native job with a current or historical relative YAML request filename that
      does not exist in the temporary directory.
    - Validate the saved job report and manifest.
    - Expect the original request_file returned unchanged without requiring that file on disk.
    """
    from ci.ci_tools.storage.manifest import write_manifest

    evidence = {
        "schema_version": 1,
        "engine": "woodpecker",
        "repository": REPO,
        "run_id": "42",
        "run_attempt": "1",
        "event": "push",
        "revision": "a" * 40,
        "workflows": ["tests"],
        "exit_code": 7,
        "passed": False,
        "request_file": recorded_path,
    }
    (tmp_path / "job.json").write_text(json.dumps(evidence))
    write_manifest(tmp_path)
    assert not (tmp_path / recorded_path).exists()
    assert run_history.build_record(tmp_path, producer(), REPO)["request_file"] == recorded_path


@pytest.mark.parametrize(
    "recorded_path",
    ["../job.yml", "/job.yml", "ci/../job.yml", "ci//job.yml", "ci/./job.yml", "job.sh", 42, []],
)
def test_invalid_recorded_job_path(tmp_path, recorded_path):
    """hosted-publication-04: Reject malformed or unsafe recorded filenames.

    Scenario:
    - Write a failed native job with an absolute, traversal, noncanonical, non-YAML or nonstring
      recorded request filename.
    - Validate the saved report and manifest.
    - Expect ValueError about an invalid recorded request file.
    """
    from ci.ci_tools.storage.manifest import write_manifest

    evidence = {
        "schema_version": 1,
        "engine": "woodpecker",
        "repository": REPO,
        "run_id": "42",
        "run_attempt": "1",
        "event": "push",
        "revision": "a" * 40,
        "workflows": ["tests"],
        "exit_code": 7,
        "passed": False,
        "request_file": recorded_path,
    }
    (tmp_path / "job.json").write_text(json.dumps(evidence))
    write_manifest(tmp_path)
    with pytest.raises(ValueError, match="Invalid recorded request file"):
        run_history.build_record(tmp_path, producer(), REPO)


@pytest.mark.parametrize(
    "path,code,expected",
    [
        (".ci/main.yml", 0, True),
        ("ci/main-job.yml", 0, True),
        ("ci/jobs/main.yml", 0, True),
        (".ci/main.yml", 1, False),
        (".ci/pr.yml", 0, False),
        ("job.dev.yml", 0, False),
        ("unknown/main.yml", 0, False),
        (None, 0, False),
        ([], 0, False),
    ],
)
def test_retained_main_job_qualification(tmp_path, path, code, expected):
    """hosted-publication-04: Only a successful recorded MAIN job qualifies as full native evidence.

    Scenario:
    - Write a job.json containing the recorded request filename and exit code from each parameter
      case.
    - Read RetainedReport.is_main_job.
    - Expect true only for the recognized MAIN YAML filenames with exit code 0; false for failed,
      PR/custom, unknown, missing or invalid filenames.
    """
    from ci.ci_tools.storage.evidence import RetainedReport

    (tmp_path / "job.json").write_text(json.dumps({"request_file": path, "exit_code": code}))
    assert RetainedReport.read(tmp_path).is_main_job is expected
