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

import pytest

from ci.ci_tools.documentation.context import generate
from ci.ci_tools.publication import hosted_publication as adapter
from ci.ci_tools.storage import hosted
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


def expect_dev_run(mock_ci, run=42, *, event="workflow_dispatch"):
    """Register a completed DEV attempt from an older direct-source workflow."""
    repo = mock_ci.repository
    producer = mock_ci.completed_run(run=run) | {"event": event}
    mock_ci.expect_gh("api", f"repos/{repo}/actions/runs/{run}/attempts/1", response=producer)


def source_request(mock_ci, source, run, *, branch="dev", revision=None, pr=0):
    """Write the controller's trusted source request using real local commit identities."""
    repo, remote, checkout = mock_ci.repository, mock_ci.remote, mock_ci.checkout
    if not any(line.startswith("commands ") for line in mock_ci.refs().splitlines()):
        tree = mock_ci.git(checkout, "rev-parse", f"{mock_ci.revision}^{{tree}}")
        controller = mock_ci.git(
            checkout, "commit-tree", tree, "-p", mock_ci.revision, "-m", "Command controller"
        )
        mock_ci.git(checkout, "push", str(remote), f"{controller}:refs/heads/commands")
    controller = mock_ci.git(remote, "rev-parse", "refs/heads/commands")
    reports = source / "reports"
    reports.mkdir(exist_ok=True)
    (reports / "request.json").write_text(
        json.dumps(
            {
                "repository": repo,
                "run_id": run,
                "attempt": 1,
                "controller_sha": controller,
                "head_sha": revision or mock_ci.revision,
                "head_branch": branch,
                "requested_pr": pr,
            }
        )
    )


def expect_controller_run(mock_ci, run=42, *, running=False, number=None, outcome="success"):
    """Register a hosted job running on commands for the recorded source request."""
    repo = mock_ci.repository
    controller = mock_ci.git(mock_ci.remote, "rev-parse", "refs/heads/commands")
    endpoint = f"repos/{repo}/actions/runs/{run}/attempts/1"
    status = "in_progress" if running else "completed"
    producer = mock_ci.completed_run(run=run, branch="commands") | {
        "head_sha": controller,
        "run_number": number or run,
        "status": status,
        "conclusion": None if running else outcome,
    }
    mock_ci.expect_gh("api", endpoint, response=producer)
    mock_ci.expect_gh(
        "api",
        endpoint + "/jobs?per_page=100",
        response={
            "total_count": 1,
            "jobs": [
                {
                    "name": "Build and test",
                    "id": run + 100,
                    "run_id": run,
                    "run_attempt": 1,
                    "status": status,
                    "conclusion": None if running else outcome,
                    "completed_at": producer["updated_at"],
                    "steps": [
                        {
                            "name": "Execute selected job",
                            "status": "completed",
                            "conclusion": outcome,
                            "completed_at": producer["updated_at"],
                        },
                        {"name": "Store build and context", "status": status},
                    ],
                }
            ],
        },
    )


def expect_current_dev(mock_ci):
    """Read the actual simulated remote DEV ref for every GitHub source check."""
    mock_ci.expect_gh(
        "api",
        f"repos/{mock_ci.repository}/git/ref/heads/dev",
        response=lambda: {
            "object": {"sha": mock_ci.git(mock_ci.remote, "rev-parse", "refs/heads/dev")}
        },
    )


def downloaded_groups(report):
    """Return the groups transferred from the recorded artifact names."""
    return [item["name"].split("-")[1] for item in report["artifacts"]]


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
    mock_ci.expect_gh("api", f"repos/{repo}/git/ref/heads/dev", response={"object": {"sha": rev}})
    mock_ci.expect_gh("api", f"repos/{repo}", response={"full_name": repo, "has_pages": enabled})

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
    assert [
        line for line in mock_ci.refs().splitlines() if not line.startswith("build/dev ")
    ] == before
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
    mock_ci.expect_gh("api", f"repos/{repo}/git/ref/heads/dev", response={"object": {"sha": rev}})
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
    assert [
        line for line in mock_ci.refs().splitlines() if not line.startswith("build/dev ")
    ] == before
    assert not mock_ci.native_calls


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


def test_documentation_only_updates_independent_ref(mock_ci):
    """sys07-04, sys07-05: Store and replace DEV context independently of existing MAIN docs."""
    import yaml

    repo, rev = mock_ci.repository, mock_ci.revision
    remote = mock_ci.remote
    source = mock_ci.root / "evidence"
    fixture(source, revision=rev)
    evidence = json.loads((source / "run.json").read_text())
    evidence["metadata"].update(
        event="workflow_dispatch", publication_policy="none", publication_environment=""
    )
    evidence["plan"]["tasks"] = ["docs-build"]
    evidence["results"] = [r for r in evidence["results"] if r["task"] == "docs-build"]
    context = source / "context"
    (context / "docs").mkdir(parents=True)
    (context / "manifest.yml").write_text(
        yaml.safe_dump(
            {
                "schema_version": 1,
                "generator": "ci-context",
                "source_revision": rev,
                "source_state": "clean",
                "entry": "catalog.yml",
            }
        )
    )
    (context / "catalog.yml").write_text("entries: []\n")
    (context / "docs/README.md").write_text("# Documentation\n")
    expect_current_dev(mock_ci)
    update_snapshot(str(remote), "doc/main", lambda root: (root / "keep").write_text("MAIN"))

    def store(run, *, corrupt=False):
        evidence["metadata"]["run_id"] = str(run)
        (source / "run.json").write_text(json.dumps(evidence))
        write_manifest(source)
        if corrupt:
            (context / "catalog.yml").write_text("tampered")
        mock_ci.retain_artifacts(source, run=run)
        expect_dev_run(mock_ci, run)
        return hosted.BuildStorage(repo, run, 1, mock_ci.root / f"report-{run}").run()

    first = store(42)
    assert first["status"] == "success", first
    assert downloaded_groups(first) == ["report", "documentation", "products", "context"]
    assert set(first["snapshots"]) == {"build/dev", "doc/dev"}
    assert git(remote, "show", "doc/main:keep") == "MAIN"
    assert git(remote, "show", "doc/dev:docs/README.md") == "# Documentation"
    manifest = yaml.safe_load(git(remote, "show", "doc/dev:manifest.yml"))
    assert manifest["publication"]["revision"] == rev
    assert manifest["publication"]["branch"] == "dev"
    assert git(remote, "rev-list", "--count", "doc/dev") == "1"
    (context / "docs/README.md").unlink()
    second = store(43)
    assert second["status"] == "success", second
    assert "docs/README.md" not in git(remote, "ls-tree", "-r", "--name-only", "doc/dev")
    assert git(remote, "rev-list", "--count", "doc/dev") == "1"
    failed = store(44, corrupt=True)
    assert failed["status"] == "failed"
    assert "checksum" in failed["error"]
    assert git(remote, "rev-parse", "doc/dev") == second["snapshots"]["doc/dev"]["sha"]


def test_native_job_context_without_products(mock_ci):
    """sys07-02, sys07-04: Publish an explicit context job without downloading or replacing build products."""
    import yaml

    repo, rev = mock_ci.repository, mock_ci.revision
    remote = mock_ci.remote
    source = mock_ci.root / "evidence"
    source.mkdir()
    evidence = {
        "schema_version": 1,
        "engine": "woodpecker",
        "repository": repo,
        "run_id": "42",
        "run_attempt": "1",
        "event": "workflow_dispatch",
        "ref": "refs/heads/dev",
        "revision": rev,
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
                "source_revision": rev,
                "source_state": "clean",
                "entry": "catalog.yml",
            }
        )
    )
    (context / "catalog.yml").write_text("entries: []")
    write_manifest(source)
    mock_ci.retain_artifacts(source)
    expect_dev_run(mock_ci)
    expect_current_dev(mock_ci)
    result = hosted.BuildStorage(repo, 42, 1, mock_ci.root / "output").run()
    assert result["status"] == "success", result
    assert downloaded_groups(result) == ["report", "context"]
    assert set(result["snapshots"]) == {"build/dev", "doc/dev"}
    record = json.loads(git(remote, "show", "build/dev:record.json"))
    assert record["build"]["workflows"] == ["context"]


def test_invalid_report_still_records_native_failure(mock_ci):
    """hosted-publication-04: A corrupt downloaded ZIP must not hide a completed attempt."""
    repo, rev = mock_ci.repository, mock_ci.revision
    mock_ci.expect_gh(
        "api",
        f"repos/{repo}/actions/runs/42/attempts/1",
        response=mock_ci.completed_run() | {"conclusion": "failure"},
    )
    expect_current_dev(mock_ci)
    name = "build-report-42-1"
    mock_ci.expect_gh(
        "api",
        f"repos/{repo}/actions/runs/42/artifacts?name={name}&per_page=100",
        response={"total_count": 1, "artifacts": [{"id": 1, "name": name, "expired": False}]},
    )
    mock_ci.expect_gh("api", f"repos/{repo}/actions/artifacts/1/zip", response=b"corrupt report")
    for group in ("documentation", "products", "context", "diagnostics"):
        mock_ci.expect_missing_artifact(group)
    before = mock_ci.refs().splitlines()
    result = hosted.BuildStorage(repo, 42, 1, mock_ci.root / "output").run()
    assert result["status"] == "failed"
    assert result["error"] == "File is not a zip file"
    assert set(result["snapshots"]) == {"build/dev"}
    record = json.loads(git(mock_ci.remote, "show", "build/dev:record.json"))
    assert record["head_sha"] == rev
    assert record["conclusion"] == "failure"
    assert record["build_evidence"] == "invalid" and record["build"] is None
    assert [
        line for line in mock_ci.refs().splitlines() if not line.startswith("build/dev ")
    ] == before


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
def test_pr_context_snapshot(mock_ci, state, passed, with_context, outcome, local):
    """hosted-publication-06, sys07-04, sys07-05, sys07-06: Store and read successful PR context."""
    import yaml

    repo = mock_ci.repository
    rev = mock_ci.advance_branch("topic")
    remote = mock_ci.remote
    source = mock_ci.root / "evidence"
    source.mkdir()
    evidence = {
        "schema_version": 1,
        "engine": "woodpecker",
        "repository": repo,
        "run_id": "42",
        "run_attempt": "1",
        "event": "workflow_dispatch",
        "ref": "refs/heads/topic",
        "revision": rev,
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
                    "source_revision": rev,
                    "source_state": "clean",
                    "entry": "_catalog.yml",
                }
            )
        )
        (context / "_catalog.yml").write_text("products: []")
    source_request(mock_ci, source, 42, branch="topic", revision=rev, pr=7)
    write_manifest(source)
    expect_controller_run(mock_ci, running=local, outcome=outcome)
    mock_ci.expect_gh(
        "api",
        f"repos/{repo}/pulls/7",
        response={
            "number": 7,
            "state": state,
            "base": {"ref": "dev", "repo": {"full_name": repo}},
            "head": {"ref": "topic", "sha": rev, "repo": {"full_name": repo}},
        },
    )
    if not local:
        mock_ci.retain_artifacts(source)
    update_snapshot(str(remote), "doc/dev", lambda root: (root / "keep").write_text("DEV"))
    options = (
        {"within_run": True, "local_source": source, "build_outcome": outcome} if local else {}
    )
    result = hosted.BuildStorage(repo, 42, 1, mock_ci.root / "output", **options).run()
    if local:
        assert result["artifacts"] == []
        assert not any(call[-1].endswith("/zip") for call in mock_ci.gh_calls)
    else:
        assert downloaded_groups(result).count("report") == 1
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
        assert manifest["publication"]["source_branch"] == "topic"
        assert manifest["publication"]["revision"] == rev
        assert git(remote, "rev-list", "--count", "doc/pr-7") == "1"
        assert git(remote, "log", "-1", "--format=%B", "doc/pr-7") == (
            "Update doc/pr-7 snapshot\n\nRepository: owner/repo"
        )
    else:
        assert "doc/pr-7" not in git(
            remote, "for-each-ref", "--format=%(refname:short)", "refs/heads"
        )


@pytest.mark.parametrize("reason", ["closed", "changed", "fork", "changed-before-write"])
def test_pr_recovery_refusal_preserves_all_refs(mock_ci, reason):
    """sys06-07, sys06-08, sys06-19: Refused PR recovery cannot alter existing snapshots."""
    repo = mock_ci.repository
    rev = mock_ci.advance_branch("topic")
    remote = mock_ci.remote
    source = mock_ci.root / "retained"
    source.mkdir()
    job = {
        "schema_version": 1,
        "engine": "woodpecker",
        "repository": repo,
        "run_id": "42",
        "run_attempt": "1",
        "event": "workflow_dispatch",
        "ref": "refs/heads/topic",
        "revision": rev,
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
    source_request(mock_ci, source, 42, branch="topic", revision=rev, pr=7)
    write_manifest(source)
    mock_ci.retain_artifacts(source)
    expect_controller_run(mock_ci)
    pr = {
        "number": 7,
        "state": "open",
        "base": {"ref": "dev", "repo": {"full_name": repo}},
        "head": {"ref": "topic", "sha": rev, "repo": {"full_name": repo}},
    }
    endpoint = f"repos/{repo}/pulls/7"
    mock_ci.expect_gh("api", endpoint, response=pr)
    first = hosted.BuildStorage(
        repo, 42, 1, mock_ci.root / "initial", mode=hosted.StorageMode.RECOVERY
    ).run()
    assert first["status"] == "success", first
    for branch in ("doc/pr-7", "doc/dev", "gh-pages", "build/dev"):
        update_snapshot(
            str(remote),
            branch,
            lambda root: (root / "keep").write_text("existing"),
            repository=repo,
        )

    if reason == "closed":
        pr["state"] = "closed"
    elif reason == "fork":
        pr["head"]["repo"]["full_name"] = "other/repo"
    elif reason == "changed":
        pr["head"]["sha"] = mock_ci.advance_branch("topic")
    before = mock_ci.refs().splitlines()
    if reason == "changed-before-write":
        # The first source check passes. Advance the real topic before the push.
        lookups = 0

        def current_pr():
            nonlocal lookups
            lookups += 1
            if lookups == 2:
                pr["head"]["sha"] = mock_ci.advance_branch("topic")
            return pr

        mock_ci.expect_gh("api", endpoint, response=current_pr)
    result = hosted.BuildStorage(
        repo, 42, 1, mock_ci.root / "refused", mode=hosted.StorageMode.RECOVERY
    ).run()
    assert result["status"] == "failed", result
    assert "PR source changed or closed" in result["error"]
    assert result["snapshots"] == {}
    if reason == "changed-before-write":
        assert lookups == 2
        assert pr["head"]["sha"] != rev
        before = [
            f"topic {pr['head']['sha']}" if line.startswith("topic ") else line for line in before
        ]
    assert mock_ci.refs().splitlines() == before


def test_workflow_storage_and_exact_recovery(mock_ci):
    """sys06-06, hosted-publication-02, sys06-05, sys06-09, sys06-19: Recover only affected workflows without changing published output."""
    repo, rev = mock_ci.repository, mock_ci.revision
    remote, tmp_path = mock_ci.remote, mock_ci.root

    def evidence(run, number, name, paths, files):
        source = tmp_path / f"run-{run}"
        source.mkdir()
        job = {
            "schema_version": 1,
            "engine": "woodpecker",
            "repository": repo,
            "run_id": str(run),
            "run_attempt": "1",
            "event": "workflow_dispatch",
            "ref": "refs/heads/dev",
            "revision": rev,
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
        source_request(mock_ci, source, run)
        write_manifest(source)
        mock_ci.retain_artifacts(source, run=run)
        expect_controller_run(mock_ci, run, number=number)
        return source

    attempts = {
        42: evidence(42, 12, "packages", ["products"], {"products/ci/ci.whl": "package"}),
        43: evidence(43, 13, "docs", ["documentation"], {"documentation/index.html": "site"}),
        44: evidence(44, 14, "ci-pytest", ["tests/ci-unit.xml"], {"tests/ci-unit.xml": "report"}),
        41: evidence(41, 11, "packages", ["products"], {"products/ci/ci.whl": "old"}),
    }
    expect_current_dev(mock_ci)
    for branch in ("doc/dev", "gh-pages"):
        update_snapshot(str(remote), branch, lambda root: (root / "keep").write_text("existing"))
    published = {branch: git(remote, "rev-parse", branch) for branch in ("doc/dev", "gh-pages")}

    for run, number in ((42, 12), (44, 14)):
        expect_controller_run(mock_ci, run, number=number, running=True)
        result = hosted.BuildStorage(
            repo,
            run,
            1,
            tmp_path / f"store-{run}",
            within_run=True,
            local_source=attempts[run],
            build_outcome="success",
        ).run()
        assert result["status"] == "success", result
        assert result["artifacts"] == []
        expect_controller_run(mock_ci, run, number=number)

    assert not any(call[-1].endswith("/zip") for call in mock_ci.gh_calls)
    latest = git(remote, "show", "build/dev:record.json")
    assert json.loads(latest)["run_id"] == 44
    assert git(remote, "show", "build/dev:output/packages/products/ci/ci.whl") == "package"
    result = hosted.BuildStorage(
        repo, 43, 1, tmp_path / "recover-docs", mode=hosted.StorageMode.RECOVERY
    ).run()
    assert result["status"] == "success", result
    assert downloaded_groups(result) == ["report", "documentation"]
    assert set(result["snapshots"]) == {"build/dev"}
    assert git(remote, "show", "build/dev:output/docs/documentation/index.html") == "site"
    assert git(remote, "show", "build/dev:record.json") == latest
    before = git(remote, "rev-parse", "build/dev")
    result = hosted.BuildStorage(
        repo, 43, 1, tmp_path / "recover-docs-again", mode=hosted.StorageMode.RECOVERY
    ).run()
    assert result["status"] == "success", result
    assert git(remote, "rev-parse", "build/dev") == before
    result = hosted.BuildStorage(
        repo, 41, 1, tmp_path / "recover-old", mode=hosted.StorageMode.RECOVERY
    ).run()
    assert result["status"] == "failed", result
    assert git(remote, "rev-parse", "build/dev") == before
    assert {branch: git(remote, "rev-parse", branch) for branch in published} == published
    mock_ci.advance_branch("dev")
    result = hosted.BuildStorage(
        repo, 44, 1, tmp_path / "recover-changed", mode=hosted.StorageMode.RECOVERY
    ).run()
    assert result["status"] == "failed", result
    assert "Integrated source changed" in result["error"]
    assert result["snapshots"] == {}
    assert git(remote, "rev-parse", "build/dev") == before
    assert {branch: git(remote, "rev-parse", branch) for branch in published} == published


def test_generated_context_survives_invalid_replacement(mock_ci):
    """uc03-07, sys07-04, sys07-05, sys07-06: Store and preserve an actual generated index."""
    repo, revision = mock_ci.repository, mock_ci.revision
    checkout, remote, tmp_path = mock_ci.checkout, mock_ci.remote, mock_ci.root
    source = tmp_path / "output"
    source.mkdir()
    measured = generate(checkout)
    shutil.copytree(measured["output"], source / "context")
    evidence = {
        "schema_version": 1,
        "engine": "woodpecker",
        "repository": repo,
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
    expect_current_dev(mock_ci)

    def store(run):
        evidence.update(run_id=str(run), run_attempt="1")
        (source / "job.json").write_text(json.dumps(evidence))
        source_request(mock_ci, source, run)
        write_manifest(source)
        expect_controller_run(mock_ci, run, running=True)
        return hosted.BuildStorage(
            repo,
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


def test_build_attempt_objects_keep_exact_sources(mock_ci):
    """hosted-publication-02, hosted-publication-04: Keep and recheck each attempt's own SHA."""
    repo, rev = mock_ci.repository, mock_ci.revision
    first_source = mock_ci.root / "first"
    second_source = mock_ci.root / "second"
    fixture(first_source, revision=rev)
    expect_dev_run(mock_ci, event="push")
    expect_current_dev(mock_ci)
    first_transfers = []
    first = hosted.BuildAttempt.read(repo, 42, 1, first_source, first_transfers, local=True)
    first.require_complete()
    first.verify_target()

    newer = mock_ci.advance_branch("dev")
    fixture(second_source, revision=newer)
    path = second_source / "run.json"
    evidence = json.loads(path.read_text())
    evidence["metadata"]["run_id"] = "43"
    path.write_text(json.dumps(evidence))
    write_manifest(second_source)
    mock_ci.expect_gh(
        "api",
        f"repos/{repo}/actions/runs/43/attempts/1",
        response=mock_ci.completed_run(run=43) | {"event": "push", "head_sha": newer},
    )
    second_transfers = []
    second = hosted.BuildAttempt.read(repo, 43, 1, second_source, second_transfers, local=True)
    second.require_complete()
    second.verify_target()
    assert first.record["run_id"] == 42
    assert first.record["head_sha"] == rev
    assert second.record["run_id"] == 43
    assert second.record["head_sha"] == newer
    assert first.source == first_source
    assert second.source == second_source
    assert first.target == second.target == "build/dev"
    assert first_transfers == second_transfers == []
    with pytest.raises(ValueError, match="Integrated source changed"):
        first.verify_target()
