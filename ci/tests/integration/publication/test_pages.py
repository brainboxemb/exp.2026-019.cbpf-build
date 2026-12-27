"""
---
kind: tests
component: hosted-publication
purpose: Verify independent Pages publication, export and final source checks.
tests: [ci/ci_tools/publication/hosted_publication.py, ci/ci_tools/storage/hosted.py]
context:
  architecture: ci/docs/architecture/publication.md
  requirements: ci/docs/design/hosted-publication.yml
---
"""

import json

import pytest

from ci.ci_tools.publication import hosted_publication as adapter
from ci.ci_tools.storage import hosted
from ci.ci_tools.storage.snapshot.git import export_pages, update_snapshot
from ci.tests.support.hosted_runs import legacy_publication_files


@pytest.mark.parametrize("enabled", [True, False])
def test_permanent_storage_uses_one_report_download(mock_ci, enabled):
    """sys06-11, sys06-12: Store build output once and publish Pages separately without rewriting the build ref."""
    repo, rev = mock_ci.repository, mock_ci.revision
    remote = mock_ci.remote
    source = mock_ci.root / "evidence"
    legacy_publication_files(source, revision=rev)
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
    assert mock_ci.git(remote, "rev-list", "--count", "build/dev") == "1"
    assert mock_ci.git(remote, "show", "build/dev:products/ci/ci.whl") == "products/ci/ci.whl"
    record = json.loads(mock_ci.git(remote, "show", "build/dev:record.json"))
    assert record["build_evidence"] == record["output_evidence"] == "verified"

    # Explicit Pages is independent and does not rewrite the build branch.
    before = mock_ci.git(remote, "rev-parse", "build/dev")
    output = mock_ci.root / "pages"
    result = adapter.PagesPublication(repo, 42, 1, output).run()
    assert result["status"] == "success", result
    assert downloaded() == expected + expected
    assert set(result["snapshots"]) == {"gh-pages"}
    assert mock_ci.git(remote, "rev-parse", "build/dev") == before
    assert "dev/documentation/index.html" in mock_ci.git(
        remote, "ls-tree", "-r", "--name-only", "gh-pages"
    )
    assert result["pages_state"] == ("ready" if enabled else "disabled")
    assert (output / "site/index.html").exists() is enabled
    assert not (output / "site/.git").exists()
    export = mock_ci.root / "recovered"
    assert export_pages(str(remote), export) == result["snapshots"]["gh-pages"]["sha"]
    assert (export / "dev/documentation/index.html").is_file()
    assert not mock_ci.native_calls


def test_failed_final_verification_never_pushes(mock_ci):
    """Do not push a snapshot if the final source check fails."""
    remote, tmp_path = mock_ci.remote, mock_ci.root
    before = mock_ci.refs()

    def mutate(root):
        (root / "index.html").write_text("new")

    def verify():
        raise ValueError("source changed")

    with pytest.raises(ValueError, match="source changed"):
        update_snapshot(
            str(remote), "gh-pages", mutate, verify=verify, export_to=tmp_path / "export"
        )
    assert mock_ci.refs() == before
