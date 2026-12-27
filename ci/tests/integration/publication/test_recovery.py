"""
---
kind: tests
component: hosted-publication
purpose: Restore selected workflow output and refuse stale or unauthorized PR recovery.
tests: [ci/ci_tools/storage/hosted.py, ci/ci_tools/storage/run_history.py]
context:
  architecture: ci/docs/architecture/publication.md
  requirements: ci/docs/design/hosted-publication.yml
---
"""

import json

import pytest

from ci.ci_tools.storage import hosted
from ci.ci_tools.storage.manifest import write_manifest
from ci.ci_tools.storage.snapshot.git import update_snapshot
from ci.tests.support.hosted_runs import (
    downloaded_groups,
    expect_controller_run,
    expect_current_dev,
    source_request,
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
    published = {
        branch: mock_ci.git(remote, "rev-parse", branch) for branch in ("doc/dev", "gh-pages")
    }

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
    latest = mock_ci.git(remote, "show", "build/dev:record.json")
    assert json.loads(latest)["run_id"] == 44
    assert mock_ci.git(remote, "show", "build/dev:output/packages/products/ci/ci.whl") == "package"
    result = hosted.BuildStorage(
        repo, 43, 1, tmp_path / "recover-docs", mode=hosted.StorageMode.RECOVERY
    ).run()
    assert result["status"] == "success", result
    assert downloaded_groups(result) == ["report", "documentation"]
    assert set(result["snapshots"]) == {"build/dev"}
    assert mock_ci.git(remote, "show", "build/dev:output/docs/documentation/index.html") == "site"
    assert mock_ci.git(remote, "show", "build/dev:record.json") == latest
    before = mock_ci.git(remote, "rev-parse", "build/dev")
    result = hosted.BuildStorage(
        repo, 43, 1, tmp_path / "recover-docs-again", mode=hosted.StorageMode.RECOVERY
    ).run()
    assert result["status"] == "success", result
    assert mock_ci.git(remote, "rev-parse", "build/dev") == before
    result = hosted.BuildStorage(
        repo, 41, 1, tmp_path / "recover-old", mode=hosted.StorageMode.RECOVERY
    ).run()
    assert result["status"] == "failed", result
    assert mock_ci.git(remote, "rev-parse", "build/dev") == before
    assert {branch: mock_ci.git(remote, "rev-parse", branch) for branch in published} == published
    mock_ci.advance_branch("dev")
    result = hosted.BuildStorage(
        repo, 44, 1, tmp_path / "recover-changed", mode=hosted.StorageMode.RECOVERY
    ).run()
    assert result["status"] == "failed", result
    assert "Integrated source changed" in result["error"]
    assert result["snapshots"] == {}
    assert mock_ci.git(remote, "rev-parse", "build/dev") == before
    assert {branch: mock_ci.git(remote, "rev-parse", branch) for branch in published} == published
