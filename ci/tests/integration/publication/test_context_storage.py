"""
---
kind: tests
component: hosted-publication
purpose: Store and replace DEV and PR navigation files without changing unrelated output.
tests: [ci/ci_tools/storage/hosted.py, ci/ci_tools/storage/run_history.py]
context:
  architecture: ci/docs/architecture/publication.md
  requirements: ci/docs/design/hosted-publication.yml
---
"""

import json
import shutil

import pytest

from ci.ci_tools.documentation.context import generate
from ci.ci_tools.storage import hosted
from ci.ci_tools.storage.manifest import write_manifest
from ci.ci_tools.storage.snapshot.git import update_snapshot
from ci.tests.support.hosted_runs import (
    downloaded_groups,
    expect_controller_run,
    expect_current_dev,
    expect_dev_run,
    legacy_publication_files,
    source_request,
)


def test_documentation_only_updates_independent_ref(mock_ci):
    """sys07-04, sys07-05: Store and replace DEV context independently of existing MAIN docs."""
    import yaml

    repo, rev = mock_ci.repository, mock_ci.revision
    remote = mock_ci.remote
    source = mock_ci.root / "evidence"
    legacy_publication_files(source, revision=rev)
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
    assert mock_ci.git(remote, "show", "doc/main:keep") == "MAIN"
    assert mock_ci.git(remote, "show", "doc/dev:docs/README.md") == "# Documentation"
    manifest = yaml.safe_load(mock_ci.git(remote, "show", "doc/dev:manifest.yml"))
    assert manifest["publication"]["revision"] == rev
    assert manifest["publication"]["branch"] == "dev"
    assert mock_ci.git(remote, "rev-list", "--count", "doc/dev") == "1"
    (context / "docs/README.md").unlink()
    second = store(43)
    assert second["status"] == "success", second
    assert "docs/README.md" not in mock_ci.git(remote, "ls-tree", "-r", "--name-only", "doc/dev")
    assert mock_ci.git(remote, "rev-list", "--count", "doc/dev") == "1"
    failed = store(44, corrupt=True)
    assert failed["status"] == "failed"
    assert "checksum" in failed["error"]
    assert mock_ci.git(remote, "rev-parse", "doc/dev") == second["snapshots"]["doc/dev"]["sha"]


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
    record = json.loads(mock_ci.git(remote, "show", "build/dev:record.json"))
    assert record["build"]["workflows"] == ["context"]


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
        record = json.loads(mock_ci.git(remote, "show", "build/pr-7:record.json"))
        assert record["conclusion"] == outcome
        assert record["build_evidence"] == "invalid"
        assert record["output_evidence"] == "invalid"
        assert "doc/pr-7" not in mock_ci.git(
            remote, "for-each-ref", "--format=%(refname:short)", "refs/heads"
        )
        return
    assert result["status"] == "success", result
    expected = {"build/pr-7", "doc/pr-7"} if passed and with_context else {"build/pr-7"}
    assert set(result["snapshots"]) == expected
    assert mock_ci.git(remote, "show", "doc/dev:keep") == "DEV"
    if passed and with_context:
        manifest = yaml.safe_load(mock_ci.git(remote, "show", "doc/pr-7:_manifest.yml"))
        assert manifest["publication"]["pr"] == 7
        assert manifest["publication"]["source_branch"] == "topic"
        assert manifest["publication"]["revision"] == rev
        assert mock_ci.git(remote, "rev-list", "--count", "doc/pr-7") == "1"
        assert mock_ci.git(remote, "log", "-1", "--format=%B", "doc/pr-7") == (
            "Update doc/pr-7 snapshot\n\nRepository: owner/repo"
        )
    else:
        assert "doc/pr-7" not in mock_ci.git(
            remote, "for-each-ref", "--format=%(refname:short)", "refs/heads"
        )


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
    before = mock_ci.git(remote, "rev-parse", "doc/dev")
    index = mock_ci.git(remote, "show", "doc/dev:modules.yml")
    assert "example.py" in index
    assert not (checkout / "build/products").exists()
    assert not (checkout / "build/documentation").exists()

    for run, invalid in ((43, "["), (44, "[]")):
        (source / "context/_manifest.yml").write_text(invalid)
        result = store(run)
        assert result["status"] == "failed"
        assert result["error"] == "Invalid context manifest"
        assert set(result["snapshots"]) == {"build/dev"}
        assert mock_ci.git(remote, "rev-parse", "doc/dev") == before
        assert mock_ci.git(remote, "show", "doc/dev:modules.yml") == index
        report = tmp_path / f"report-{run}" / "publication.json"
        assert json.loads(report.read_text()) == result
