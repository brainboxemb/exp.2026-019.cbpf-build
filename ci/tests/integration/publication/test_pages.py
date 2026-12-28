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

from ci.ci_tools.cli import main
from ci.ci_tools.storage import hosted
from ci.ci_tools.storage.snapshot.git import export_pages, update_snapshot
from ci.tests.support.hosted_runs import active_controller, legacy_publication_files


def request_publication(mock_ci, monkeypatch, capsys, *, expected="success"):
    """Forward an actual owner dispatch to the real hosted publication entry point."""
    controller = active_controller(mock_ci)
    repo = mock_ci.repository
    expected_dispatch = mock_ci.expect_dispatch(
        "publication.yml", "main", {"operation": "publish", "run": "42", "attempt": "1"}
    )
    command = mock_ci.submit("/ci publish 42 1")
    assert command["result"] == {"run_id": 42, "attempt": 1, "state": "requested"}
    (dispatch,) = [call for call in mock_ci.gh_calls if call[:2] == ("workflow", "run")]
    assert dispatch == expected_dispatch
    inputs = dict(
        dispatch[i + 1].split("=", 1) for i, arg in enumerate(dispatch) if arg == "-f"
    )
    mock_ci.checkout_ref("commands")
    event = mock_ci.root / "publication-event.json"
    event.write_text(
        json.dumps(
            {
                "repository": {"full_name": repo, "owner": {"id": 42}},
                "sender": {"id": 7, "login": "github-actions[bot]"},
                "inputs": inputs,
            }
        )
    )
    runner_output = mock_ci.root / "publication-output.txt"
    runner_summary = mock_ci.root / "publication-summary.md"
    for key, value in {
        "GITHUB_EVENT_PATH": str(event),
        "GITHUB_EVENT_NAME": "workflow_dispatch",
        "GITHUB_REF": "refs/heads/main",
        "PUBLICATION_REVISION": controller,
        "GITHUB_OUTPUT": str(runner_output),
        "GITHUB_STEP_SUMMARY": str(runner_summary),
    }.items():
        monkeypatch.setenv(key, value)
    output = mock_ci.root / "pages"
    capsys.readouterr()
    assert main(["hosted-publication", "--output", str(output)]) == int(expected != "success")
    report = json.loads((output / "publication.json").read_text())
    assert json.loads(capsys.readouterr().out) == report
    assert report["status"] == expected
    assert report["publisher_revision"] == controller
    ready = report["status"] == "success" and report["pages_state"] == "ready"
    assert runner_output.read_text() == f"pages_ready={str(ready).lower()}\n"
    assert f"Publisher revision: {controller}" in runner_summary.read_text()
    assert (report["run_id"], report["attempt"]) == (42, 1)
    return report, output


@pytest.mark.parametrize("enabled", [True, False])
def test_permanent_storage_uses_one_report_download(mock_ci, enabled, monkeypatch, capsys):
    """uc03-08, sys06-11, sys06-12, hosted-publication-03: Publish only on explicit owner request.

    Scenario:
    - Store verified build output, then request Pages through the remote CLI.
    - Forward the actual workflow inputs to the trusted publication entry point.
    - Verify the independent Pages ref, complete site and runner deployment flag.
    - Leave the existing build and source refs unchanged; do not run a new build.
    """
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
    result, output = request_publication(mock_ci, monkeypatch, capsys)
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


@pytest.mark.parametrize("problem", ["missing", "corrupt"])
def test_invalid_publication_preserves_previous_site(mock_ci, monkeypatch, capsys, problem):
    """uc03-08, sys05-04, hosted-publication-04: Reject incomplete output without deploying.

    Scenario:
    - Retain a completed run whose site is missing or differs from its manifest.
    - Start from a previously published Pages snapshot and submit an owner request.
    - The trusted CLI must report failure, preserve all refs and withhold the
      Pages deployment flag. No rebuild or partial website export is allowed.
    """
    repo, rev = mock_ci.repository, mock_ci.revision
    remote = mock_ci.remote
    source = mock_ci.root / "evidence"
    legacy_publication_files(source, revision=rev)
    site = source / "documentation/index.html"
    if problem == "missing":
        site.unlink()
        mock_ci.expect_missing_artifact("documentation")
    else:
        site.write_text("changed after manifest")
    mock_ci.retain_artifacts(source)
    mock_ci.expect_gh(
        "api",
        f"repos/{repo}/actions/runs/42/attempts/1",
        response=mock_ci.completed_run() | {"event": "push"},
    )
    mock_ci.expect_gh("api", f"repos/{repo}/git/ref/heads/dev", response={"object": {"sha": rev}})
    active_controller(mock_ci)
    update_snapshot(str(remote), "gh-pages", lambda root: (root / "index.html").write_text("old"))
    before = mock_ci.refs()
    result, output = request_publication(mock_ci, monkeypatch, capsys, expected="failed")
    assert result["snapshots"] == {}
    assert result["pages_state"] == "not requested"
    assert result["error"]
    assert mock_ci.refs() == before
    assert mock_ci.git(remote, "show", "gh-pages:index.html") == "old"
    assert not (output / "site").exists()
    assert not mock_ci.native_calls


@pytest.mark.parametrize(
    "ref,sender,error",
    [
        ("refs/heads/dev", {"id": 42}, "explicit MAIN request"),
        ("refs/heads/main", {"id": 7, "login": "other"}, "Only owner or trusted command"),
    ],
)
def test_untrusted_publication_is_refused_before_download(mock_ci, monkeypatch, ref, sender, error):
    """hosted-publication-03: A non-MAIN or unauthorized event cannot access retained output."""
    event = mock_ci.root / "untrusted.json"
    event.write_text(
        json.dumps(
            {
                "repository": {"full_name": mock_ci.repository, "owner": {"id": 42}},
                "sender": sender,
                "inputs": {"operation": "publish", "run": "42", "attempt": "1"},
            }
        )
    )
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))
    monkeypatch.setenv("GITHUB_EVENT_NAME", "workflow_dispatch")
    monkeypatch.setenv("GITHUB_REF", ref)
    before = mock_ci.refs()
    with pytest.raises(ValueError, match=error):
        main(["hosted-publication", "--output", str(mock_ci.root / "refused")])
    assert not mock_ci.gh_calls and not mock_ci.native_calls
    assert mock_ci.refs() == before
    assert not (mock_ci.root / "refused").exists()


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
