"""Exercise trusted publication orchestration with real generated Git refs.

---
kind: tests
component: hosted-publication
purpose: "Exercise trusted publication orchestration with real generated Git refs."
context:
  architecture: ci/docs/architecture/publication.md
  requirements: ci/docs/requirements/hosted-publication.yml
---
"""

import json
import shutil
import subprocess
from datetime import datetime, timezone

import pytest

from ci.ci_tools.adapters import hosted_publication as adapter, run_history
from ci.ci_tools.adapters.snapshot import update_snapshot, export_pages
from ci.ci_tools.planning.run_record import LEGACY_TASKS
from ci.ci_tools.reporting.artifacts import wheel_manifest
from ci.ci_tools.reporting.manifest import write_manifest

REPO = "owner/repo"
REV = "a" * 40


def git(root, *args):
    return subprocess.check_output(["git", *args], cwd=root,
                                   stderr=subprocess.PIPE, text=True).strip()


@pytest.fixture
def remote(tmp_path):
    path = tmp_path / "remote.git"
    git(tmp_path, "init", "--bare", str(path))
    return path


def native(**changes):
    now = datetime.now(timezone.utc).isoformat()
    return {"id": 42, "run_attempt": 1, "run_number": 12,
            "status": "completed", "conclusion": "success",
            "repository": {"full_name": REPO}, "head_repository": {"full_name": REPO},
            "path": ".github/workflows/ci.yml", "event": "push", "head_sha": REV,
            "head_branch": "dev", "run_started_at": now, "updated_at": now, **changes}


def fixture(root):
    root.mkdir()
    for name in ("products/ci/ci.whl", "products/library/lib.whl", "documentation/index.html"):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(name)
    metadata = {"repository": REPO, "run_id": "42", "run_attempt": "1",
                "event": "push", "ref": "refs/heads/dev", "revision": REV,
                "source_state": "clean", "publication_policy": "full",
                "publication_environment": "dev"}
    (root / "run.json").write_text(json.dumps({
        "metadata": metadata, "passed": True, "plan": {"tasks": list(LEGACY_TASKS)},
        "results": [{"task": t, "status": "passed", "exit_code": 0, "duration_s": 0.1}
                    for t in LEGACY_TASKS],
        "timing_s": {"total": 0.6}, "wheels": wheel_manifest(root),
    }))
    write_manifest(root)


@pytest.mark.parametrize("enabled", [True, False])
def test_permanent_storage_uses_one_report_download(monkeypatch, tmp_path, remote, enabled):
    source = tmp_path / "evidence"
    fixture(source)
    monkeypatch.setattr(adapter, "read_run", lambda *args: native())
    monkeypatch.setattr(adapter, "verify_source", lambda *args: (REV, 12))
    monkeypatch.setattr(adapter, "_pages_enabled", lambda *args: enabled)
    monkeypatch.setattr(adapter, "gh_json", lambda *args: {"object": {"sha": REV}})
    monkeypatch.setattr(adapter, "update_snapshot",
                        lambda _, branch, mutation, **kw: update_snapshot(str(remote), branch, mutation, **kw))
    monkeypatch.setattr(run_history, "update_snapshot", adapter.update_snapshot)
    downloads = []

    def download(repository, run, attempt, group, destination, **kwargs):
        downloads.append(group)
        if group == "report":
            for name in ("manifest.json", "run.json"):
                shutil.copyfile(source / name, destination / name)
        else:
            shutil.copytree(source / group, destination / group)
        return {"name": group, "downloaded_bytes": 10}

    monkeypatch.setattr(adapter, "download_group", download)
    monkeypatch.setattr(run_history, "download_group", download)
    output = tmp_path / "publication"
    result = adapter.process_run(REPO, 42, 1, output)
    assert result["status"] == "success", result
    assert downloads == ["report", "documentation", "products"]
    assert set(result["snapshots"]) == {"runs/42-1", "build", "gh-pages"}
    for branch in result["snapshots"]:
        assert git(remote, "rev-list", "--count", branch) == "1"
    assert git(remote, "show", "build:dev/products/ci/ci.whl") == "products/ci/ci.whl"
    assert "dev/documentation/index.html" in git(remote, "ls-tree", "-r", "--name-only", "gh-pages")
    assert result["pages_state"] == ("ready" if enabled else "disabled")
    assert (output / "site/index.html").exists() is enabled
    assert not (output / "site/.git").exists()
    export = tmp_path / "recovered"
    assert export_pages(str(remote), export) == result["snapshots"]["gh-pages"]["sha"]
    assert (export / "dev/documentation/index.html").is_file()


def test_failed_native_run_is_recorded_without_build_products(monkeypatch, tmp_path, remote):
    """hosted-publication-01: retain failed attempt in its own ref without products."""
    monkeypatch.setattr(adapter, "read_run", lambda *args: native(conclusion="failure"))
    monkeypatch.setattr(run_history, "download_group", lambda *args, **kw: None)
    monkeypatch.setattr(adapter, "update_snapshot",
                        lambda _, branch, mutation, **kw: update_snapshot(str(remote), branch, mutation, **kw))
    monkeypatch.setattr(run_history, "update_snapshot", adapter.update_snapshot)
    result = adapter.process_run(REPO, 42, 1, tmp_path / "output")
    assert result["status"] == "success"
    assert set(result["snapshots"]) == {"runs/42-1"}
    record = json.loads(git(remote, "show", "runs/42-1:record.json"))
    assert record["conclusion"] == "failure"
    assert record["build"] is None


def test_pr_publication_requires_explicit_request():
    producer = native(event="pull_request", head_branch="feature/topic")
    metadata = {"publication_environment": "test", "publication_policy": "report",
                "ref": "refs/pull/5/merge"}
    assert adapter.select_publication(producer, metadata, explicit=False) is None
    assert adapter.select_publication(producer, metadata, explicit=True).directory == "test/pr-5"
    assert adapter.select_publication(native(conclusion="failure"), metadata, explicit=True) is None


def test_permanent_publication_must_match_branch():
    with pytest.raises(ValueError, match="differs"):
        adapter.select_publication(native(), {"publication_environment": "main",
                                              "publication_policy": "full"}, explicit=False)


def test_failed_final_verification_never_pushes(remote, tmp_path):
    def mutate(root):
        (root / "index.html").write_text("new")
    def verify():
        raise ValueError("source changed")
    with pytest.raises(ValueError, match="source changed"):
        update_snapshot(str(remote), "gh-pages", mutate, verify=verify,
                        export_to=tmp_path / "export")
    assert git(remote, "for-each-ref", "refs/heads") == ""


def test_documentation_only_updates_independent_ref(monkeypatch, tmp_path, remote):
    """Retain documentation without downloading wheels or rendered HTML."""
    import yaml

    source = tmp_path / "evidence"
    fixture(source)
    evidence = json.loads((source / "run.json").read_text())
    evidence["metadata"].update(event="workflow_dispatch", publication_policy="none",
                                publication_environment="")
    evidence["plan"]["tasks"] = ["docs-build"]
    evidence["results"] = [r for r in evidence["results"] if r["task"] == "docs-build"]
    (source / "run.json").write_text(json.dumps(evidence))
    context = source / "context"
    (context / "docs").mkdir(parents=True)
    (context / "manifest.yml").write_text(yaml.safe_dump({
        "schema_version": 1, "generator": "ci-context", "source_revision": REV,
        "source_state": "clean", "entry": "catalog.yml"}))
    (context / "catalog.yml").write_text("entries: []\n")
    (context / "docs/README.md").write_text("# Documentation\n")
    write_manifest(source)

    monkeypatch.setattr(adapter, "read_run", lambda *args: native(event="workflow_dispatch"))
    monkeypatch.setattr(adapter, "verify_source", lambda *args: (REV, 12))
    monkeypatch.setattr(adapter, "gh_json", lambda *args: {"object": {"sha": REV}})
    monkeypatch.setattr(adapter, "update_snapshot",
                        lambda _, branch, mutation, **kw: update_snapshot(str(remote), branch, mutation, **kw))
    monkeypatch.setattr(run_history, "update_snapshot", adapter.update_snapshot)
    downloads = []

    def download(repository, run, attempt, group, destination, **kwargs):
        downloads.append(group)
        if group == "report":
            for name in ("manifest.json", "run.json"):
                shutil.copyfile(source / name, destination / name)
        else:
            shutil.copytree(source / group, destination / group)
        return {"name": group, "downloaded_bytes": 10}

    monkeypatch.setattr(adapter, "download_group", download)
    monkeypatch.setattr(run_history, "download_group", download)
    update_snapshot(str(remote), "doc/main", lambda root: (root / "keep").write_text("MAIN"))
    first = adapter.process_run(REPO, 42, 1, tmp_path / "publication")
    assert first["status"] == "success", first
    assert downloads == ["report", "context"]
    assert set(first["snapshots"]) == {"runs/42-1", "doc/dev"}
    assert git(remote, "show", "doc/main:keep") == "MAIN"
    assert git(remote, "show", "doc/dev:docs/README.md") == "# Documentation"
    manifest = yaml.safe_load(git(remote, "show", "doc/dev:manifest.yml"))
    assert manifest["publication"]["revision"] == REV
    assert manifest["publication"]["branch"] == "dev"
    assert git(remote, "rev-list", "--count", "doc/dev") == "1"
    (context / "docs/README.md").unlink()
    write_manifest(source)
    second = adapter.process_run(REPO, 42, 1, tmp_path / "second")
    assert second["status"] == "success", second
    assert "docs/README.md" not in git(remote, "ls-tree", "-r", "--name-only", "doc/dev")
    assert git(remote, "rev-list", "--count", "doc/dev") == "1"
    (context / "catalog.yml").write_text("tampered")
    failed = adapter.process_run(REPO, 42, 1, tmp_path / "failed")
    assert failed["status"] == "failed"
    assert "checksum" in failed["error"]
    assert git(remote, "rev-parse", "doc/dev") == second["snapshots"]["doc/dev"]["sha"]


def test_native_job_context_without_products(monkeypatch, tmp_path, remote):
    """Publish an explicit context job without downloading or replacing build products."""
    import yaml

    source = tmp_path / "evidence"
    source.mkdir()
    evidence = {"schema_version": 1, "engine": "woodpecker", "repository": REPO,
                "run_id": "42", "run_attempt": "1", "event": "workflow_dispatch",
                "ref": "refs/heads/dev", "revision": REV, "source_state": "clean",
                "workflows": ["context"], "request_file": "job.yml",
                "passed": True, "exit_code": 0, "duration_s": 0.2, "total_s": 0.3,
                "test_counts": None}
    (source / "job.json").write_text(json.dumps(evidence))
    context = source / "context"
    context.mkdir()
    (context / "manifest.yml").write_text(yaml.safe_dump({
        "generator": "ci-context", "schema_version": 1, "source_revision": REV,
        "source_state": "clean", "entry": "catalog.yml"}))
    (context / "catalog.yml").write_text("entries: []")
    write_manifest(source)
    monkeypatch.setattr(adapter, "read_run", lambda *args: native(event="workflow_dispatch"))
    monkeypatch.setattr(adapter, "verify_source", lambda *args: (REV, 12))
    monkeypatch.setattr(adapter, "gh_json", lambda *args: {"object": {"sha": REV}})
    monkeypatch.setattr(adapter, "update_snapshot",
                        lambda _, branch, mutation, **kw: update_snapshot(str(remote), branch, mutation, **kw))
    monkeypatch.setattr(run_history, "update_snapshot", adapter.update_snapshot)
    downloads = []
    def download(repository, run, attempt, group, destination, **kwargs):
        downloads.append(group)
        if group == "report":
            for name in ("job.json", "manifest.json"):
                shutil.copyfile(source / name, destination / name)
        else:
            shutil.copytree(source / group, destination / group)
        return {"name": group, "downloaded_bytes": 10}
    monkeypatch.setattr(adapter, "download_group", download)
    monkeypatch.setattr(run_history, "download_group", download)
    result = adapter.process_run(REPO, 42, 1, tmp_path / "output")
    assert result["status"] == "success", result
    assert downloads == ["report", "context"]
    assert set(result["snapshots"]) == {"runs/42-1", "doc/dev"}
    record = json.loads(git(remote, "show", "runs/42-1:record.json"))
    assert record["build"]["workflows"] == ["context"]


def test_invalid_report_still_records_native_failure(monkeypatch, tmp_path, remote):
    """hosted-publication-04: Corrupt evidence must not hide a completed attempt."""
    monkeypatch.setattr(adapter, "read_run", lambda *args: native(conclusion="failure"))
    def invalid(*args, **kw):
        raise ValueError("corrupt report")
    monkeypatch.setattr(run_history, "download_group", invalid)
    monkeypatch.setattr(run_history, "update_snapshot",
                        lambda _, branch, mutation, **kw: update_snapshot(str(remote), branch, mutation, **kw))
    result = adapter.process_run(REPO, 42, 1, tmp_path / "output")
    assert result["status"] == "failed"
    assert result["error"] == "corrupt report"
    assert set(result["snapshots"]) == {"runs/42-1"}
    record = json.loads(git(remote, "show", "runs/42-1:record.json"))
    assert record["conclusion"] == "failure"
    assert record["build_evidence"] == "invalid" and record["build"] is None
    assert git(remote, "for-each-ref", "--format=%(refname:short)", "refs/heads") == "runs/42-1"


def test_recovery_keeps_verified_record_on_missing_report(monkeypatch, tmp_path, remote):
    """hosted-publication-01: Recovery cannot erase previously verified job results."""
    producer = native(event="workflow_dispatch", head_branch="feature/example")
    record = run_history.native_record(producer, REPO, {"revision": REV, "workflows": ["tests"]})
    monkeypatch.setattr(run_history, "read_run", lambda *args: producer)
    monkeypatch.setattr(run_history, "download_group", lambda *args, **kw: None)
    monkeypatch.setattr(run_history, "update_snapshot",
                        lambda _, branch, mutation, **kw: update_snapshot(str(remote), branch, mutation, **kw))
    first = run_history.write_run_record(REPO, record)
    result = run_history.record_attempt(REPO, 42, 1)
    assert result["status"] == "success"
    assert result["observed_evidence"] == "unavailable"
    assert result["sha"] == first
    assert json.loads(git(remote, "show", "runs/42-1:record.json")) == record


def test_recovery_ref_retry_is_idempotent(monkeypatch, tmp_path, remote):
    """hosted-publication-01: Reload the same ref after a concurrent write."""
    record = run_history.native_record(native(), REPO)
    seen = []
    def write(_, branch, mutation, **kw):
        seen.append(branch)
        if len(seen) == 1:
            update_snapshot(str(remote), branch, mutation, **kw)
            raise subprocess.CalledProcessError(1, "git push")
        return update_snapshot(str(remote), branch, mutation, **kw)
    monkeypatch.setattr(run_history, "update_snapshot", write)
    sha = run_history.write_run_record(REPO, record)
    assert seen == ["runs/42-1", "runs/42-1"]
    assert git(remote, "rev-parse", "runs/42-1") == sha
    assert git(remote, "rev-list", "--count", "runs/42-1") == "1"
    assert git(remote, "ls-tree", "-r", "--name-only", "runs/42-1") == "record.json"


def test_scheduled_reconciliation_does_not_publish_products(monkeypatch, tmp_path):
    """hosted-publication-03: Schedule executes only run reconciliation and records its revision."""
    event = tmp_path / "event.json"
    event.write_text(json.dumps({"repository": {"full_name": REPO}}))
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))
    monkeypatch.setenv("GITHUB_EVENT_NAME", "schedule")
    monkeypatch.setenv("GITHUB_REF", "refs/heads/main")
    monkeypatch.setenv("PUBLICATION_REVISION", REV)
    output = tmp_path / "output"
    native_output = tmp_path / "github-output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(native_output))
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    monkeypatch.setattr(adapter, "sync_recent", lambda repo: {
        "repository": repo, "operation": "sync", "status": "success", "remaining": 0,
        "pages_state": "not requested", "snapshots": {}, "artifacts": [], "records": [], "errors": []})
    def unexpected(*args, **kwargs):
        pytest.fail("Scheduled history must not publish")
    monkeypatch.setattr(adapter, "process_run", unexpected)
    monkeypatch.setattr(adapter, "redeploy", unexpected)
    assert adapter.hosted_cli(["--output", str(output)]) == 0
    assert json.loads((output / "publication.json").read_text())["publisher_revision"] == REV
    assert native_output.read_text() == "pages_ready=false\n"


def test_publication_listener_uses_trusted_ref_and_independent_schedule():
    """hosted-publication-03: MAIN listener schedules reconciliation without checking out candidate code."""
    from pathlib import Path
    import yaml
    root = Path(__file__).resolve().parents[3]
    workflow = yaml.load((root / ".github/workflows/publication.yml").read_text(), Loader=yaml.BaseLoader)
    assert workflow["on"]["schedule"] == [{"cron": "17,47 * * * *"}]
    assert workflow["on"]["workflow_run"]["workflows"] == ["CI"]
    assert "run-record-reconciliation" in workflow["concurrency"]["group"]
    steps = workflow["jobs"]["storage"]["steps"]
    checkout = next(step for step in steps if step.get("uses", "").startswith("actions/checkout@"))
    assert checkout["with"] == {"ref": "refs/heads/commands", "fetch-depth": "1", "persist-credentials": "false"}
