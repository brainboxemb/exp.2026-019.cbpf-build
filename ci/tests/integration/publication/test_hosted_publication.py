"""
---
kind: tests
component: hosted-publication
purpose: "Exercise hosted storage and independent Pages publication with real generated Git refs."
tests:
  - ci/ci_tools/publication/hosted_publication.py
  - ci/ci_tools/storage/hosted.py
context:
  architecture: ci/docs/architecture/publication.md
  requirements: ci/docs/design/hosted-publication.yml
---
"""

# Prepare retained run files and simulated GitHub API responses, then store them
# in real temporary Git repositories. Check independent build, context and Pages
# updates, refusal of stale or incomplete output, and preservation of previous refs.
# Also check the native workflow's trusted source and explicit publication settings.

import json
import shutil
import subprocess
from datetime import UTC, datetime

import pytest

from ci.ci_tools.documentation.context import generate
from ci.ci_tools.publication import hosted_publication as adapter
from ci.ci_tools.publication.pages import source as pages_source
from ci.ci_tools.storage import build_output, hosted, run_history
from ci.ci_tools.storage.artifacts import wheel_manifest
from ci.ci_tools.storage.manifest import write_manifest
from ci.ci_tools.storage.run_record import LEGACY_TASKS
from ci.ci_tools.storage.snapshot.git import export_pages, update_snapshot

REPO = "owner/repo"
REV = "a" * 40


def git(root, *args):
    return subprocess.check_output(
        ["git", *args], cwd=root, stderr=subprocess.PIPE, text=True
    ).strip()


@pytest.fixture
def remote(tmp_path):
    path = tmp_path / "remote.git"
    git(tmp_path, "init", "--bare", str(path))
    return path


def native(**changes):
    now = datetime.now(UTC).isoformat()
    return {
        "id": 42,
        "run_attempt": 1,
        "run_number": 12,
        "status": "completed",
        "conclusion": "success",
        "repository": {"full_name": REPO},
        "head_repository": {"full_name": REPO},
        "path": ".github/workflows/ci.yml",
        "event": "push",
        "head_sha": REV,
        "head_branch": "dev",
        "run_started_at": now,
        "updated_at": now,
        **changes,
    }


def fixture(root, *, revision=REV):
    root.mkdir()
    for name in ("products/ci/ci.whl", "products/library/lib.whl", "documentation/index.html"):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(name)
    metadata = {
        "repository": REPO,
        "run_id": "42",
        "run_attempt": "1",
        "event": "push",
        "ref": "refs/heads/dev",
        "revision": revision,
        "source_state": "clean",
        "publication_policy": "full",
        "publication_environment": "dev",
    }
    (root / "run.json").write_text(
        json.dumps(
            {
                "metadata": metadata,
                "passed": True,
                "plan": {"tasks": list(LEGACY_TASKS)},
                "results": [
                    {"task": t, "status": "passed", "exit_code": 0, "duration_s": 0.1}
                    for t in LEGACY_TASKS
                ],
                "timing_s": {"total": 0.6},
                "wheels": wheel_manifest(root),
            }
        )
    )
    write_manifest(root)


@pytest.mark.parametrize("enabled", [True, False])
def test_permanent_storage_uses_one_report_download(mock_ci, enabled):
    """sys06-11, sys06-12: Store build output once and publish Pages separately without rewriting the build ref."""
    repo, rev = mock_ci.repository, mock_ci.revision
    remote = mock_ci.remote
    source = mock_ci.root / "evidence"
    fixture(source, revision=rev)
    ids = mock_ci.retain_artifacts(source)
    mock_ci.expect_gh(
        "api",
        f"repos/{repo}/actions/runs/42/attempts/1",
        response=mock_ci.completed_run() | {"event": "push"},
    )
    mock_ci.expect_gh(
        "api", f"repos/{repo}/git/ref/heads/dev", response={"object": {"sha": rev}}
    )
    mock_ci.expect_gh(
        "api", f"repos/{repo}", response={"full_name": repo, "has_pages": enabled}
    )

    def downloaded():
        return [call[1] for call in mock_ci.gh_calls if call[-1].endswith("/zip")]

    expected = [
        f"repos/{repo}/actions/artifacts/{ids[group]}/zip"
        for group in ("report", "documentation", "products")
    ]
    before = mock_ci.refs().splitlines()
    result = hosted.BuildStorage(repo, 42, 1, mock_ci.root / "publication").run()
    assert result["status"] == "success", result
    assert downloaded() == expected
    assert set(result["snapshots"]) == {"build/dev"}
    assert result["pages_state"] == "not requested"
    assert [line for line in mock_ci.refs().splitlines() if not line.startswith("build/dev ")] == before
    assert git(remote, "rev-list", "--count", "build/dev") == "1"
    assert git(remote, "show", "build/dev:products/ci/ci.whl") == "products/ci/ci.whl"
    record = json.loads(git(remote, "show", "build/dev:record.json"))
    assert record["build_evidence"] == record["output_evidence"] == "verified"

    # Explicit Pages is independent and does not rewrite the build branch.
    before = git(remote, "rev-parse", "build/dev")
    output = mock_ci.root / "pages"
    result = adapter.PagesPublication(repo, 42, 1, output).run()
    assert result["status"] == "success", result
    assert downloaded() == expected + expected
    assert set(result["snapshots"]) == {"gh-pages"}
    assert git(remote, "rev-parse", "build/dev") == before
    assert "dev/documentation/index.html" in git(remote, "ls-tree", "-r", "--name-only", "gh-pages")
    assert result["pages_state"] == ("ready" if enabled else "disabled")
    assert (output / "site/index.html").exists() is enabled
    assert not (output / "site/.git").exists()
    export = mock_ci.root / "recovered"
    assert export_pages(str(remote), export) == result["snapshots"]["gh-pages"]["sha"]
    assert (export / "dev/documentation/index.html").is_file()
    assert not mock_ci.native_calls


def test_failed_native_run_is_recorded_without_build_products(mock_ci):
    """hosted-publication-01: Retain a failed attempt even when no artifacts were produced."""
    repo, rev = mock_ci.repository, mock_ci.revision
    mock_ci.expect_gh(
        "api",
        f"repos/{repo}/actions/runs/42/attempts/1",
        response=mock_ci.completed_run() | {"conclusion": "failure"},
    )
    mock_ci.expect_gh(
        "api", f"repos/{repo}/git/ref/heads/dev", response={"object": {"sha": rev}}
    )
    for group in ("report", "documentation", "products", "context", "diagnostics"):
        mock_ci.expect_missing_artifact(group)
    before = mock_ci.refs().splitlines()
    result = hosted.BuildStorage(repo, 42, 1, mock_ci.root / "output").run()
    assert result["status"] == "success", result
    assert set(result["snapshots"]) == {"build/dev"}
    assert result["artifacts"] == []
    record = json.loads(mock_ci.git(mock_ci.remote, "show", "build/dev:record.json"))
    assert record["conclusion"] == "failure"
    assert record["build"] is None
    assert [line for line in mock_ci.refs().splitlines() if not line.startswith("build/dev ")] == before
    assert not mock_ci.native_calls


def test_pr_publication_requires_explicit_request():
    """sys06-11: Publish successful PR output only on an explicit request."""
    producer = native(event="pull_request", head_branch="feature/topic")
    metadata = {
        "publication_environment": "test",
        "publication_policy": "report",
        "ref": "refs/pull/5/merge",
    }
    assert adapter.select_publication(producer, metadata, explicit=False) is None
    assert adapter.select_publication(producer, metadata, explicit=True).directory == "test/pr-5"
    assert adapter.select_publication(native(conclusion="failure"), metadata, explicit=True) is None


def test_permanent_publication_must_match_branch():
    """Reject publication when the requested environment differs from the producer branch."""
    with pytest.raises(ValueError, match="differs"):
        adapter.select_publication(
            native(),
            {"publication_environment": "main", "publication_policy": "full"},
            explicit=False,
        )


def test_failed_final_verification_never_pushes(remote, tmp_path):
    """Do not push a snapshot if the final source check fails."""

    def mutate(root):
        (root / "index.html").write_text("new")

    def verify():
        raise ValueError("source changed")

    with pytest.raises(ValueError, match="source changed"):
        update_snapshot(
            str(remote), "gh-pages", mutate, verify=verify, export_to=tmp_path / "export"
        )
    assert git(remote, "for-each-ref", "refs/heads") == ""


def test_documentation_only_updates_independent_ref(monkeypatch, tmp_path, remote):
    """sys07-04, sys07-05: Retain documentation without downloading wheels or rendered HTML."""
    import yaml

    source = tmp_path / "evidence"
    fixture(source)
    evidence = json.loads((source / "run.json").read_text())
    evidence["metadata"].update(
        event="workflow_dispatch", publication_policy="none", publication_environment=""
    )
    evidence["plan"]["tasks"] = ["docs-build"]
    evidence["results"] = [r for r in evidence["results"] if r["task"] == "docs-build"]
    (source / "run.json").write_text(json.dumps(evidence))
    context = source / "context"
    (context / "docs").mkdir(parents=True)
    (context / "manifest.yml").write_text(
        yaml.safe_dump(
            {
                "schema_version": 1,
                "generator": "ci-context",
                "source_revision": REV,
                "source_state": "clean",
                "entry": "catalog.yml",
            }
        )
    )
    (context / "catalog.yml").write_text("entries: []\n")
    (context / "docs/README.md").write_text("# Documentation\n")
    write_manifest(source)

    monkeypatch.setattr(
        hosted, "read_run", lambda *args, **kwargs: native(event="workflow_dispatch")
    )
    monkeypatch.setattr(pages_source, "verify_source", lambda *args, **kwargs: (REV, 12))
    monkeypatch.setattr(adapter, "gh_json", lambda *args: {"object": {"sha": REV}})
    monkeypatch.setattr(build_output, "gh_json", adapter.gh_json)
    monkeypatch.setattr(
        hosted,
        "update_snapshot",
        lambda _, branch, mutation, **kw: update_snapshot(str(remote), branch, mutation, **kw),
    )
    downloads = []

    def download(repository, run, attempt, group, destination, **kwargs):
        downloads.append(group)
        if group == "report":
            for name in ("manifest.json", "run.json"):
                shutil.copyfile(source / name, destination / name)
        else:
            shutil.copytree(source / group, destination / group)
        return {"name": group, "downloaded_bytes": 10}

    monkeypatch.setattr(build_output, "download_group", download)
    monkeypatch.setattr(run_history, "download_group", download)
    update_snapshot(str(remote), "doc/main", lambda root: (root / "keep").write_text("MAIN"))
    first = hosted.BuildStorage(REPO, 42, 1, tmp_path / "publication").run()
    assert first["status"] == "success", first
    assert downloads == ["report", "documentation", "products", "context"]
    assert set(first["snapshots"]) == {"build/dev", "doc/dev"}
    assert git(remote, "show", "doc/main:keep") == "MAIN"
    assert git(remote, "show", "doc/dev:docs/README.md") == "# Documentation"
    manifest = yaml.safe_load(git(remote, "show", "doc/dev:manifest.yml"))
    assert manifest["publication"]["revision"] == REV
    assert manifest["publication"]["branch"] == "dev"
    assert git(remote, "rev-list", "--count", "doc/dev") == "1"
    (context / "docs/README.md").unlink()
    write_manifest(source)
    second = hosted.BuildStorage(REPO, 42, 1, tmp_path / "second").run()
    assert second["status"] == "success", second
    assert "docs/README.md" not in git(remote, "ls-tree", "-r", "--name-only", "doc/dev")
    assert git(remote, "rev-list", "--count", "doc/dev") == "1"
    (context / "catalog.yml").write_text("tampered")
    failed = hosted.BuildStorage(REPO, 42, 1, tmp_path / "failed").run()
    assert failed["status"] == "failed"
    assert "checksum" in failed["error"]
    assert git(remote, "rev-parse", "doc/dev") == second["snapshots"]["doc/dev"]["sha"]


def test_native_job_context_without_products(monkeypatch, tmp_path, remote):
    """sys07-02, sys07-04: Publish an explicit context job without downloading or replacing build products."""
    import yaml

    source = tmp_path / "evidence"
    source.mkdir()
    evidence = {
        "schema_version": 1,
        "engine": "woodpecker",
        "repository": REPO,
        "run_id": "42",
        "run_attempt": "1",
        "event": "workflow_dispatch",
        "ref": "refs/heads/dev",
        "revision": REV,
        "source_state": "clean",
        "workflows": ["context"],
        "request_file": "job.yml",
        "passed": True,
        "exit_code": 0,
        "duration_s": 0.2,
        "total_s": 0.3,
        "test_counts": None,
    }
    (source / "job.json").write_text(json.dumps(evidence))
    context = source / "context"
    context.mkdir()
    (context / "manifest.yml").write_text(
        yaml.safe_dump(
            {
                "generator": "ci-context",
                "schema_version": 1,
                "source_revision": REV,
                "source_state": "clean",
                "entry": "catalog.yml",
            }
        )
    )
    (context / "catalog.yml").write_text("entries: []")
    write_manifest(source)
    monkeypatch.setattr(
        hosted, "read_run", lambda *args, **kwargs: native(event="workflow_dispatch")
    )
    monkeypatch.setattr(pages_source, "verify_source", lambda *args, **kwargs: (REV, 12))
    monkeypatch.setattr(adapter, "gh_json", lambda *args: {"object": {"sha": REV}})
    monkeypatch.setattr(build_output, "gh_json", adapter.gh_json)
    monkeypatch.setattr(
        hosted,
        "update_snapshot",
        lambda _, branch, mutation, **kw: update_snapshot(str(remote), branch, mutation, **kw),
    )
    downloads = []

    def download(repository, run, attempt, group, destination, **kwargs):
        downloads.append(group)
        if group == "report":
            for name in ("job.json", "manifest.json"):
                shutil.copyfile(source / name, destination / name)
        else:
            shutil.copytree(source / group, destination / group)
        return {"name": group, "downloaded_bytes": 10}

    monkeypatch.setattr(build_output, "download_group", download)
    monkeypatch.setattr(run_history, "download_group", download)
    result = hosted.BuildStorage(REPO, 42, 1, tmp_path / "output").run()
    assert result["status"] == "success", result
    assert downloads == ["report", "context"]
    assert set(result["snapshots"]) == {"build/dev", "doc/dev"}
    record = json.loads(git(remote, "show", "build/dev:record.json"))
    assert record["build"]["workflows"] == ["context"]


def test_invalid_report_still_records_native_failure(monkeypatch, tmp_path, remote):
    """hosted-publication-04: Corrupt evidence must not hide a completed attempt."""
    monkeypatch.setattr(hosted, "read_run", lambda *args, **kwargs: native(conclusion="failure"))

    def invalid(*args, **kw):
        raise ValueError("corrupt report")

    monkeypatch.setattr(run_history, "download_group", invalid)
    monkeypatch.setattr(build_output, "download_group", lambda *args, **kw: None)
    monkeypatch.setattr(build_output, "gh_json", lambda *args: {"object": {"sha": REV}})
    monkeypatch.setattr(
        hosted,
        "update_snapshot",
        lambda _, branch, mutation, **kw: update_snapshot(str(remote), branch, mutation, **kw),
    )
    result = hosted.BuildStorage(REPO, 42, 1, tmp_path / "output").run()
    assert result["status"] == "failed"
    assert result["error"] == "corrupt report"
    assert set(result["snapshots"]) == {"build/dev"}
    record = json.loads(git(remote, "show", "build/dev:record.json"))
    assert record["conclusion"] == "failure"
    assert record["build_evidence"] == "invalid" and record["build"] is None
    assert git(remote, "for-each-ref", "--format=%(refname:short)", "refs/heads") == "build/dev"


def test_publication_listener_has_no_history_schedule():
    """hosted-publication-03, sys05-09, sys05-10, sys05-11, sys05-12: No historical run scan; use the trusted commands ref."""
    from pathlib import Path

    import yaml

    root = Path(__file__).resolve().parents[4]
    workflow = yaml.load(
        (root / ".github/workflows/publication.yml").read_text(), Loader=yaml.BaseLoader
    )
    assert "schedule" not in workflow["on"]
    assert "workflow_run" not in workflow["on"]
    controller = yaml.load((root / ".github/workflows/ci.yml").read_text(), Loader=yaml.BaseLoader)
    assert set(controller["jobs"]) == {"job"}
    job = controller["jobs"]["job"]
    assert job["permissions"]["contents"] == "write"
    assert "github.event.pull_request.head.repo.full_name == github.repository" in job["if"]
    assert "github.head_ref == 'dev'" in job["if"]
    storage = next(step for step in job["steps"] if step.get("name") == "Store build and context")
    assert "always()" in storage["if"]
    assert "refs/heads/commands" in storage["if"]
    assert "steps.identity.outcome == 'success'" in storage["if"]
    assert "--local-source" in storage["run"]
    assert "steps.execute.outcome" in storage["env"]["BUILD_OUTCOME"]
    assert sum(step.get("uses", "").startswith("actions/checkout@") for step in job["steps"]) == 1
    assert not (root / ".github/workflows/storage.yml").exists()
    # sys-22: title is presentation, not a serialization of request identity.
    title = controller["run-name"]
    assert "CI — PR #{0}" in title and "'DEV'" in title and "'MAIN'" in title
    assert "inputs.expected_revision" not in title and "github.sha" not in title
    assert " — custom" in title and "inputs.selection" in title
    request = next(
        step for step in job["steps"] if step.get("name") == "Record validated source request"
    )
    assert "reports/request.json" in request["run"]
    assert "controller_sha" in request["run"] and "requested_pr" in request["run"]
    listener = yaml.load(
        (root / ".github/workflows/commands.yml").read_text(), Loader=yaml.BaseLoader
    )
    assert "github.event.comment.body" in listener["run-name"]
    assert "github.actor_id" in listener["run-name"]
    assert workflow["on"]["workflow_dispatch"]["inputs"]["operation"]["options"] == [
        "publish",
        "redeploy",
    ]
    checkout = next(
        step
        for step in workflow["jobs"]["storage"]["steps"]
        if step.get("uses", "").startswith("actions/checkout@")
    )
    assert checkout["with"]["ref"] == "refs/heads/commands"


@pytest.mark.parametrize("state,expected", [("open", "build/pr-7"), ("closed", None)])
def test_resolve_explicit_pr(monkeypatch, state, expected):
    """hosted-publication-02: Only the current open PR receives output."""
    pr = {
        "number": 7,
        "state": state,
        "base": {"ref": "dev", "repo": {"full_name": REPO}},
        "head": {"ref": "feature/test", "sha": REV, "repo": {"full_name": REPO}},
    }
    monkeypatch.setattr(build_output, "gh_json", lambda *args: pr)
    producer = native(event="workflow_dispatch", head_branch="feature/test")
    record = {"build": {"pr": 7}}
    if expected is None:
        with pytest.raises(ValueError, match="closed"):
            build_output.target_branch(REPO, producer, record)
    else:
        assert build_output.target_branch(REPO, producer, record) == expected


@pytest.mark.parametrize("local", [False, True])
@pytest.mark.parametrize(
    "state,passed,with_context,outcome",
    [
        ("open", True, True, "success"),
        ("open", False, True, "failure"),
        ("open", True, False, "success"),
        ("closed", True, True, "success"),
        ("open", False, True, "success"),
        ("open", True, True, "failure"),
    ],
)
def test_pr_context_snapshot(
    monkeypatch, tmp_path, remote, state, passed, with_context, outcome, local
):
    """hosted-publication-06, sys07-04, sys07-05, sys07-06: Store and read successful PR context."""
    import yaml

    source = tmp_path / "evidence"
    source.mkdir()
    evidence = {
        "schema_version": 1,
        "engine": "woodpecker",
        "repository": REPO,
        "run_id": "42",
        "run_attempt": "1",
        "event": "workflow_dispatch",
        "ref": "refs/heads/feature/topic",
        "revision": REV,
        "source_state": "clean",
        "pr": 7,
        "workflows": ["context"] if with_context else ["ci-pytest"],
        "passed": passed,
        "exit_code": 0 if passed else 1,
        "duration_s": 0.2,
        "total_s": 0.3,
        "test_counts": None,
    }
    (source / "job.json").write_text(json.dumps(evidence))
    if with_context:
        context = source / "context"
        context.mkdir()
        (context / "_manifest.yml").write_text(
            yaml.safe_dump(
                {
                    "generator": "ci-context",
                    "schema_version": 3,
                    "source_revision": REV,
                    "source_state": "clean",
                    "entry": "_catalog.yml",
                }
            )
        )
        (context / "_catalog.yml").write_text("products: []")
    write_manifest(source)
    producer = native(
        event="workflow_dispatch",
        head_branch="feature/topic",
        requested_pr=7,
        conclusion=outcome,
        execution_outcome=outcome,
    )
    pr = {
        "number": 7,
        "state": state,
        "base": {"ref": "dev", "repo": {"full_name": REPO}},
        "head": {"ref": "feature/topic", "sha": REV, "repo": {"full_name": REPO}},
    }
    monkeypatch.setattr(hosted, "read_run", lambda *args, **kwargs: producer)
    monkeypatch.setattr(build_output, "gh_json", lambda *args: pr)
    monkeypatch.setattr(
        hosted,
        "update_snapshot",
        lambda _, branch, mutation, **kw: update_snapshot(str(remote), branch, mutation, **kw),
    )

    def download(repository, run, attempt, group, destination, **kwargs):
        assert not local, "Local storage must not download artifacts"
        if group == "report":
            for name in ("job.json", "manifest.json"):
                shutil.copyfile(source / name, destination / name)
        elif group == "context":
            shutil.copytree(source / group, destination / group)
        else:
            return None
        return {"name": group, "downloaded_bytes": 10}

    monkeypatch.setattr(build_output, "download_group", download)
    monkeypatch.setattr(run_history, "download_group", download)
    update_snapshot(str(remote), "doc/dev", lambda root: (root / "keep").write_text("DEV"))
    options = (
        {"within_run": True, "local_source": source, "build_outcome": producer["conclusion"]}
        if local
        else {}
    )
    result = hosted.BuildStorage(REPO, 42, 1, tmp_path / "output", **options).run()
    if local:
        assert result["artifacts"] == []
    if state == "closed":
        assert result["status"] == "failed"
        assert not result["snapshots"]
        return
    if passed != (outcome == "success"):
        assert result["status"] == "failed"
        assert result["error"] == "Build outcome mismatch"
        assert set(result["snapshots"]) == {"build/pr-7"}
        record = json.loads(git(remote, "show", "build/pr-7:record.json"))
        assert record["conclusion"] == outcome
        assert record["build_evidence"] == "invalid"
        assert record["output_evidence"] == "invalid"
        assert "doc/pr-7" not in git(
            remote, "for-each-ref", "--format=%(refname:short)", "refs/heads"
        )
        return
    assert result["status"] == "success", result
    expected = {"build/pr-7", "doc/pr-7"} if passed and with_context else {"build/pr-7"}
    assert set(result["snapshots"]) == expected
    assert git(remote, "show", "doc/dev:keep") == "DEV"
    if passed and with_context:
        manifest = yaml.safe_load(git(remote, "show", "doc/pr-7:_manifest.yml"))
        assert manifest["publication"]["pr"] == 7
        assert manifest["publication"]["source_branch"] == "feature/topic"
        assert manifest["publication"]["revision"] == REV
        assert git(remote, "rev-list", "--count", "doc/pr-7") == "1"
        assert git(remote, "log", "-1", "--format=%B", "doc/pr-7") == (
            "Update doc/pr-7 snapshot\n\nRepository: owner/repo"
        )
    else:
        assert "doc/pr-7" not in git(
            remote, "for-each-ref", "--format=%(refname:short)", "refs/heads"
        )


@pytest.mark.parametrize("reason", ["closed", "changed", "fork", "changed-before-write"])
def test_pr_recovery_refusal_preserves_all_refs(monkeypatch, tmp_path, remote, reason):
    """sys06-07, sys06-08, sys06-19: Refused PR recovery cannot alter existing snapshots."""
    source = tmp_path / "source"
    source.mkdir()
    job = {
        "schema_version": 1,
        "engine": "woodpecker",
        "repository": REPO,
        "run_id": "42",
        "run_attempt": "1",
        "event": "workflow_dispatch",
        "ref": "refs/heads/feature/topic",
        "revision": REV,
        "source_state": "clean",
        "pr": 7,
        "workflows": ["ci-pytest"],
        "workflow_results": {"ci-pytest": {"exit_code": 0, "paths": []}},
        "parameters": {},
        "passed": True,
        "exit_code": 0,
        "duration_s": 0.1,
        "total_s": 0.2,
    }
    (source / "job.json").write_text(json.dumps(job))
    write_manifest(source)
    producer = native(event="workflow_dispatch", head_branch="feature/topic", requested_pr=7)
    pr = {
        "number": 7,
        "state": "open",
        "base": {"ref": "dev", "repo": {"full_name": REPO}},
        "head": {"ref": "feature/topic", "sha": REV, "repo": {"full_name": REPO}},
    }
    monkeypatch.setattr(hosted, "read_run", lambda *args, **kwargs: producer)
    monkeypatch.setattr(
        hosted,
        "update_snapshot",
        lambda _, branch, mutation, **kw: update_snapshot(str(remote), branch, mutation, **kw),
    )

    def download(repository, run, attempt, group, destination, **kwargs):
        assert (repository, run, attempt) == (REPO, 42, 1)
        if group == "report":
            for name in ("job.json", "manifest.json"):
                shutil.copyfile(source / name, destination / name)
            return {"name": group, "downloaded_bytes": 10}
        return None

    monkeypatch.setattr(run_history, "download_group", download)
    monkeypatch.setattr(build_output, "download_group", download)
    monkeypatch.setattr(build_output, "gh_json", lambda *args: pr)
    first = hosted.BuildStorage(
        REPO, 42, 1, tmp_path / "initial", mode=hosted.StorageMode.RECOVERY
    ).run()
    assert first["status"] == "success", first
    for branch in ("doc/pr-7", "doc/dev", "gh-pages", "build/dev"):
        update_snapshot(
            str(remote),
            branch,
            lambda root: (root / "keep").write_text("existing"),
            repository=REPO,
        )
    before = git(remote, "for-each-ref", "--format=%(refname) %(objectname)", "refs/heads")

    def current_pr(*args):
        if reason == "closed":
            pr["state"] = "closed"
        elif reason == "fork":
            pr["head"]["repo"]["full_name"] = "other/repo"
        else:
            pr["head"]["sha"] = "b" * 40
        return pr

    if reason == "changed-before-write":
        # The first lookup passes. The real snapshot writer must recheck the source.
        responses = iter((pr, {**pr, "head": {**pr["head"], "sha": "b" * 40}}))
        monkeypatch.setattr(build_output, "gh_json", lambda *args: next(responses))
    else:
        monkeypatch.setattr(build_output, "gh_json", current_pr)
    result = hosted.BuildStorage(
        REPO, 42, 1, tmp_path / "refused", mode=hosted.StorageMode.RECOVERY
    ).run()
    assert result["status"] == "failed", result
    assert "PR source changed or closed" in result["error"]
    assert result["snapshots"] == {}
    assert git(remote, "for-each-ref", "--format=%(refname) %(objectname)", "refs/heads") == before


def test_workflow_storage_and_exact_recovery(monkeypatch, tmp_path, remote):
    """sys06-06, hosted-publication-02, sys06-05, sys06-09, sys06-19: Recover only affected workflows without changing published output."""

    def evidence(run, number, name, paths, files):
        source = tmp_path / f"run-{run}"
        source.mkdir()
        job = {
            "schema_version": 1,
            "engine": "woodpecker",
            "repository": REPO,
            "run_id": str(run),
            "run_attempt": "1",
            "event": "workflow_dispatch",
            "ref": "refs/heads/dev",
            "revision": REV,
            "source_state": "clean",
            "workflows": [name],
            "workflow_results": {name: {"exit_code": 0, "paths": paths}},
            "parameters": {},
            "request_file": None,
            "passed": True,
            "exit_code": 0,
            "duration_s": 0.1,
        }
        (source / "job.json").write_text(json.dumps(job))
        for filename, value in files.items():
            output = source / filename
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(value)
        write_manifest(source)
        return source, native(id=run, run_number=number, event="workflow_dispatch")

    attempts = {
        42: evidence(42, 12, "packages", ["products"], {"products/ci/ci.whl": "package"}),
        43: evidence(43, 13, "docs", ["documentation"], {"documentation/index.html": "site"}),
        44: evidence(44, 14, "ci-pytest", ["tests/ci-unit.xml"], {"tests/ci-unit.xml": "report"}),
        41: evidence(41, 11, "packages", ["products"], {"products/ci/ci.whl": "old"}),
    }
    monkeypatch.setattr(hosted, "read_run", lambda repository, run, attempt, **kw: attempts[run][1])
    monkeypatch.setattr(build_output, "gh_json", lambda *args: {"object": {"sha": REV}})
    monkeypatch.setattr(
        hosted,
        "update_snapshot",
        lambda _, branch, mutation, **kw: update_snapshot(str(remote), branch, mutation, **kw),
    )

    def download(repository, run, attempt, group, destination, **kwargs):
        source = attempts[run][0]
        if group == "report":
            for name in ("job.json", "manifest.json"):
                shutil.copyfile(source / name, destination / name)
        elif group == "diagnostics":
            shutil.copytree(source / "tests", destination / "tests")
        else:
            shutil.copytree(source / group, destination / group)
        return {"name": group, "downloaded_bytes": 10}

    monkeypatch.setattr(build_output, "download_group", download)
    monkeypatch.setattr(run_history, "download_group", download)

    for branch in ("doc/dev", "gh-pages"):
        update_snapshot(str(remote), branch, lambda root: (root / "keep").write_text("existing"))
    published = {branch: git(remote, "rev-parse", branch) for branch in ("doc/dev", "gh-pages")}

    for run in (42, 44):
        result = hosted.BuildStorage(
            REPO,
            run,
            1,
            tmp_path / f"store-{run}",
            within_run=True,
            local_source=attempts[run][0],
            build_outcome="success",
        ).run()
        assert result["status"] == "success", result

    latest = git(remote, "show", "build/dev:record.json")
    assert json.loads(latest)["run_id"] == 44
    assert git(remote, "show", "build/dev:output/packages/products/ci/ci.whl") == "package"
    result = hosted.BuildStorage(
        REPO, 43, 1, tmp_path / "recover-docs", mode=hosted.StorageMode.RECOVERY
    ).run()
    assert result["status"] == "success", result
    assert set(result["snapshots"]) == {"build/dev"}
    assert git(remote, "show", "build/dev:output/docs/documentation/index.html") == "site"
    assert git(remote, "show", "build/dev:record.json") == latest
    before = git(remote, "rev-parse", "build/dev")
    result = hosted.BuildStorage(
        REPO, 43, 1, tmp_path / "recover-docs-again", mode=hosted.StorageMode.RECOVERY
    ).run()
    assert result["status"] == "success", result
    assert git(remote, "rev-parse", "build/dev") == before
    result = hosted.BuildStorage(
        REPO, 41, 1, tmp_path / "recover-old", mode=hosted.StorageMode.RECOVERY
    ).run()
    assert result["status"] == "failed", result
    assert git(remote, "rev-parse", "build/dev") == before
    assert {branch: git(remote, "rev-parse", branch) for branch in published} == published
    monkeypatch.setattr(build_output, "gh_json", lambda *args: {"object": {"sha": "b" * 40}})
    result = hosted.BuildStorage(
        REPO, 44, 1, tmp_path / "recover-changed", mode=hosted.StorageMode.RECOVERY
    ).run()
    assert result["status"] == "failed", result
    assert "Integrated source changed" in result["error"]
    assert result["snapshots"] == {}
    assert git(remote, "rev-parse", "build/dev") == before
    assert {branch: git(remote, "rev-parse", branch) for branch in published} == published


def test_generated_context_survives_invalid_replacement(monkeypatch, tmp_path, remote):
    """uc03-07, sys07-04, sys07-05, sys07-06: Store and preserve an actual generated index."""
    checkout = tmp_path / "source"
    checkout.mkdir()
    git(checkout, "init", "-b", "dev")
    git(checkout, "config", "user.name", "Context test")
    git(checkout, "config", "user.email", "test@example.invalid")
    (checkout / "example.py").write_text('"""Example source."""\n')
    (checkout / ".gitignore").write_text("build/\n")
    git(checkout, "add", ".")
    git(checkout, "commit", "-m", "Example source")
    revision = git(checkout, "rev-parse", "HEAD")
    source = tmp_path / "output"
    source.mkdir()
    measured = generate(checkout)
    shutil.copytree(measured["output"], source / "context")
    evidence = {
        "schema_version": 1,
        "engine": "woodpecker",
        "repository": REPO,
        "event": "workflow_dispatch",
        "ref": "refs/heads/dev",
        "revision": revision,
        "source_state": "clean",
        "workflows": ["context"],
        "workflow_results": {"context": {"exit_code": 0, "paths": ["context"]}},
        "parameters": {},
        "exit_code": 0,
        "passed": True,
    }
    monkeypatch.setattr(build_output, "gh_json", lambda *args: {"object": {"sha": revision}})
    monkeypatch.setattr(
        hosted,
        "update_snapshot",
        lambda _, branch, mutation, **kw: update_snapshot(str(remote), branch, mutation, **kw),
    )

    def store(run):
        evidence.update(run_id=str(run), run_attempt="1")
        (source / "job.json").write_text(json.dumps(evidence))
        write_manifest(source)
        producer = native(
            id=run,
            run_number=run,
            head_sha=revision,
            event="workflow_dispatch",
            execution_outcome="success",
        )
        monkeypatch.setattr(hosted, "read_run", lambda *args, **kwargs: producer)
        return hosted.BuildStorage(
            REPO,
            run,
            1,
            tmp_path / f"report-{run}",
            within_run=True,
            local_source=source,
            build_outcome="success",
        ).run()

    result = store(42)
    assert result["status"] == "success", result
    assert set(result["snapshots"]) == {"build/dev", "doc/dev"}
    before = git(remote, "rev-parse", "doc/dev")
    index = git(remote, "show", "doc/dev:modules.yml")
    assert "example.py" in index
    assert not (checkout / "build/products").exists()
    assert not (checkout / "build/documentation").exists()

    for run, invalid in ((43, "["), (44, "[]")):
        (source / "context/_manifest.yml").write_text(invalid)
        result = store(run)
        assert result["status"] == "failed"
        assert result["error"] == "Invalid context manifest"
        assert set(result["snapshots"]) == {"build/dev"}
        assert git(remote, "rev-parse", "doc/dev") == before
        assert git(remote, "show", "doc/dev:modules.yml") == index
        report = tmp_path / f"report-{run}" / "publication.json"
        assert json.loads(report.read_text()) == result


def test_build_attempt_objects_keep_exact_sources(monkeypatch, tmp_path):
    """hosted-publication-02, hosted-publication-04: Keep and recheck each attempt's own SHA."""
    first_source = tmp_path / "first"
    second_source = tmp_path / "second"
    fixture(first_source)
    fixture(second_source)
    newer = "b" * 40
    path = second_source / "run.json"
    evidence = json.loads(path.read_text())
    evidence["metadata"].update(run_id="43", revision=newer)
    path.write_text(json.dumps(evidence))
    write_manifest(second_source)
    revisions = {42: REV, 43: newer}
    monkeypatch.setattr(
        hosted,
        "read_run",
        lambda repository, run, attempt, **kw: native(id=run, head_sha=revisions[run]),
    )
    current = REV
    monkeypatch.setattr(build_output, "gh_json", lambda *args: {"object": {"sha": current}})
    first_transfers = []
    first = hosted.BuildAttempt.read(REPO, 42, 1, first_source, first_transfers, local=True)
    first.require_complete()
    first.verify_target()
    current = newer
    second_transfers = []
    second = hosted.BuildAttempt.read(REPO, 43, 1, second_source, second_transfers, local=True)
    second.require_complete()
    second.verify_target()
    assert first.record["run_id"] == 42
    assert first.record["head_sha"] == REV
    assert second.record["run_id"] == 43
    assert second.record["head_sha"] == newer
    assert first.source == first_source
    assert second.source == second_source
    assert first.target == second.target == "build/dev"
    assert first_transfers == second_transfers == []
    with pytest.raises(ValueError, match="Integrated source changed"):
        first.verify_target()
