"""
---
kind: tests
component: command-integration
purpose: Execute basic owner commands through the real CLI in an isolated CI environment.
tests: [ci/ci_tools/cli.py, ci/ci_tools/application/application.py, ci/ci_tools/commands/dispatcher.py]
context:
  architecture: ci/docs/architecture/execution.md
---
"""

# These are command-level integration tests. Start at the real CLI, use a real
# checkout and local Git refs, simulate gh responses and native execution,
# then inspect the reported outcome, files and actual local Git changes.

import base64
import json

import pytest

from ci.ci_tools.cli import main


@pytest.mark.parametrize(
    "target,branch,pr,mode,request_file,selection,workflow",
    [
        ("pr 1", "topic", 1, "job", ".ci/pr.yml", None, "ci-pytest"),
        ("dev", "dev", None, "job", ".ci/dev.yml", None, "ci-pytest"),
        ("main", "main", None, "main", ".ci/main.yml", None, "ci-pytest"),
        ("pr 1 custom", "topic", 1, "custom", "job.pr.yml", None, "other"),
        ("dev custom", "dev", None, "custom", "job.dev.yml", None, "other"),
        (
            "pr 1 ci-pytest PYTEST_SELECTION=ci/tests/test_example.py",
            "topic",
            1,
            "selection",
            None,
            "ci-pytest PYTEST_SELECTION=ci/tests/test_example.py",
            "ci-pytest",
        ),
        ("dev ci-pytest", "dev", None, "selection", None, "ci-pytest", "ci-pytest"),
    ],
)
def test_job_command_to_retained_result(
    mock_ci, target, branch, pr, mode, request_file, selection, workflow
):
    """uc03-01, commands-05, commands-06, job-01, job-02, job-03, job-04, sys01-10: Execute the requested job through the CLI.

    Scenario:
    - Create a committed checkout with standard PR/DEV/MAIN and custom PR/DEV jobs.
    - Submit an owner job command and simulate the GitHub response for its current head.
    - Expect the exact workflow request, source SHA, target and original command data.
    - Execute the selected job locally with simulated Woodpecker and inspect job.json,
      workflow results and the manifest. No live workflow is started.
    """
    repo, rev = mock_ci.repository, mock_ci.revision
    command = f"/ci job {target}"
    if pr is not None:
        mock_ci.expect_gh(
            "api",
            f"repos/{repo}/pulls/{pr}",
            response={
                "number": pr,
                "state": "open",
                "head": {"ref": branch, "sha": rev, "repo": {"full_name": repo}},
                "base": {"ref": "dev", "repo": {"full_name": repo}},
            },
        )
    else:
        mock_ci.expect_gh(
            "api", f"repos/{repo}/git/ref/heads/{branch}", response={"object": {"sha": rev}}
        )
    inputs = {"target": mode, "expected_revision": rev}
    if branch != "main":
        inputs.update(source_branch=branch, pr=str(pr or ""))
    else:
        mock_ci.expect_gh(
            "api",
            f"repos/{repo}/contents/.github/workflows/ci.yml?ref={rev}",
            response={"content": base64.b64encode(b"\n      build_origin:\n").decode()},
        )
    if selection:
        inputs["selection"] = selection
    inputs["build_origin"] = json.dumps(mock_ci.origin(command), separators=(",", ":"))
    dispatch = mock_ci.expect_dispatch("ci.yml", "main" if branch == "main" else "commands", inputs)
    report = mock_ci.submit(command)
    assert report["result"]["revision"] == rev
    assert report["result"]["state"] == "requested"
    assert report["result"]["branch"] == branch
    assert report["result"]["pr"] == pr
    assert report["result"]["mode"] == ("standard" if mode in ("job", "main") else mode)
    assert mock_ci.gh_calls.count(dispatch) == 1
    assert not mock_ci.native_calls

    # Simulate the hosted handoff from the actual workflow arguments.
    sent = next(call for call in mock_ci.gh_calls if call[:2] == ("workflow", "run"))
    actual = dict(sent[i + 1].split("=", 1) for i, arg in enumerate(sent) if arg == "-f")
    selected = actual.get("selection")
    actual_pr = int(actual["pr"]) if actual.get("pr") else None
    actual_branch = actual.get("source_branch", "main")
    actual_request = {
        "job": ".ci/pr.yml" if actual_pr else ".ci/dev.yml",
        "main": ".ci/main.yml",
        "custom": "job.pr.yml" if actual_pr else "job.dev.yml",
        "selection": None,
    }[actual["target"]]
    output = mock_ci.build(
        branch=actual_branch, pr=actual_pr, request=actual_request, selection=selected
    )
    job = json.loads((output / "job.json").read_text())
    assert job["revision"] == actual["expected_revision"]
    assert job["request_file"] == request_file
    assert job["pr"] == pr
    expected = [workflow, "packages"] if branch == "main" else [workflow]
    assert job["workflows"] == expected
    assert all(job["workflow_results"][name]["exit_code"] == 0 for name in expected)
    assert json.loads((output / "manifest.json").read_text())["producer"] == job
    assert len(mock_ci.native_calls) == 1
    if selection:
        assert job["selection"] == selection
        selector = (
            selection.split("PYTEST_SELECTION=", 1)[1]
            if "PYTEST_SELECTION=" in selection
            else "ci/tests"
        )
        assert job["parameters"] == {"PYTEST_SELECTION": selector}
        assert f"PYTEST_SELECTION={selector}" in mock_ci.native_calls[0]
    else:
        assert job["parameters"] == {}


@pytest.mark.parametrize("stale", [False, True])
def test_merge_command(mock_ci, stale):
    """uc03-02, sys01-10, sys03-01, sys03-05, merge-01: Check and merge a verified PR.

    Scenario:
    - Create a topic commit adding a file not present on DEV or MAIN.
    - Supply open PR 1 to DEV and retained successful evidence for the topic SHA
      or the earlier DEV SHA.
    - Submit /ci merge 1 check, then /ci merge 1. Simulate GitHub applying the
      guarded squash request to the local Git remote.
    - Verify the actual DEV commit and file, or unchanged refs on stale evidence.
      Neither command starts a subsequent DEV job.
    """
    repo, base = mock_ci.repository, mock_ci.revision
    checkout = mock_ci.checkout
    mock_ci.git(checkout, "switch", "-c", "topic")
    mock_ci.write("feature.txt", "Merged feature\n")
    mock_ci.git(checkout, "add", "feature.txt")
    mock_ci.git(checkout, "commit", "-m", "Topic change")
    rev = mock_ci.git(checkout, "rev-parse", "HEAD")
    mock_ci.git(checkout, "push", str(mock_ci.remote), "HEAD:refs/heads/topic")
    mock_ci.git(checkout, "switch", "dev")
    before = mock_ci.refs()
    pr = {
        "number": 1,
        "state": "OPEN",
        "headRefOid": rev,
        "headRefName": "topic",
        "baseRefName": "dev",
        "isCrossRepository": False,
        "isDraft": False,
        "mergeable": "MERGEABLE",
        "statusCheckRollup": [],
    }
    mock_ci.expect_gh(
        "pr",
        "view",
        "1",
        "--repo",
        repo,
        "--json",
        "number,headRefName,baseRefName,headRefOid,isCrossRepository,state,isDraft,mergeable,statusCheckRollup",
        response=pr,
    )
    record = {
        "repository": repo,
        "target": "build/pr-1",
        "requested_pr": 1,
        "head_sha": base if stale else rev,
        "conclusion": "success",
        "build_evidence": "verified",
        "output_evidence": "verified",
        "build": {"revision": base if stale else rev, "exit_code": 0},
    }
    mock_ci.expect_gh(
        "api",
        f"repos/{repo}/contents/record.json?ref=build%2Fpr-1",
        response={"content": base64.b64encode(json.dumps(record).encode()).decode()},
    )
    status = "failed" if stale else "success"
    checked = mock_ci.submit("/ci merge 1 check", status=status)
    assert mock_ci.refs() == before
    if not stale:
        assert checked["result"] == {
            "number": 1,
            "method": "squash",
            "head_sha": rev,
            "target": "dev",
        }

        def squash_merge():
            # Simulate the GitHub merge API using the local DEV and topic commits.
            mock_ci.git(checkout, "merge", "--squash", "topic")
            mock_ci.git(checkout, "commit", "-m", "Squash PR 1")
            merged = mock_ci.git(checkout, "rev-parse", "HEAD")
            mock_ci.git(checkout, "push", str(mock_ci.remote), "HEAD:refs/heads/dev")
            return {"merged": True, "sha": merged}

        mock_ci.expect_gh(
            "api",
            "--method",
            "PUT",
            f"repos/{repo}/pulls/1/merge",
            "-f",
            f"sha={rev}",
            "-f",
            "merge_method=squash",
            response=squash_merge,
        )
    applied = mock_ci.submit("/ci merge 1", status=status)
    writes = [call for call in mock_ci.gh_calls if "PUT" in call]
    assert len(writes) == int(not stale)
    if stale:
        assert "no successful verified build" in checked["error"]
        assert "no successful verified build" in applied["error"]
        assert mock_ci.refs() == before
    else:
        merged = mock_ci.git(mock_ci.remote, "rev-parse", "refs/heads/dev")
        assert applied["result"]["merge_sha"] == merged
        assert mock_ci.git(mock_ci.remote, "show", "dev:feature.txt") == "Merged feature"
        assert mock_ci.git(mock_ci.remote, "rev-list", "--parents", "-n", "1", merged) == (
            f"{merged} {base}"
        )
        assert mock_ci.refs().splitlines() == [f"dev {merged}", f"main {base}", f"topic {rev}"]
    assert not any(call[:2] == ("workflow", "run") for call in mock_ci.gh_calls)
    assert not mock_ci.native_calls


def test_cleanup_command(mock_ci):
    """uc03-04: Preview and delete only a merged topic branch in a local remote.

    Scenario:
    - The local bare Git remote contains main, dev and topic at the reviewed SHA.
    - Simulate GitHub reporting topic as merged into DEV.
    - Submit cleanup preview and expect no ref changes; then submit cleanup apply.
    - Expect topic deleted through the real Git lease, main and dev unchanged,
      and the retained command report to identify the deleted branch.
    """
    repo, rev = mock_ci.repository, mock_ci.revision
    mock_ci.expect_gh(
        "api", f"repos/{repo}", response={"full_name": repo, "default_branch": "main"}
    )
    mock_ci.expect_gh(
        "api",
        f"repos/{repo}/branches?per_page=100&page=1",
        response=[
            {"name": name, "commit": {"sha": rev}, "protected": False}
            for name in ("main", "dev", "topic")
        ],
    )
    mock_ci.expect_gh(
        "api",
        f"repos/{repo}/pulls?state=all&per_page=100&page=1",
        response=[
            {
                "number": 1,
                "state": "closed",
                "merged_at": "2026-01-01T10:00:00Z",
                "head": {"ref": "topic", "sha": rev, "repo": {"full_name": repo}},
                "base": {"ref": "dev", "repo": {"full_name": repo}},
            }
        ],
    )
    before = mock_ci.refs()
    preview = mock_ci.submit("/ci cleanup preview")
    assert mock_ci.refs() == before
    assert {item["name"]: item["status"] for item in preview["result"]["branches"]}[
        "topic"
    ] == "eligible"
    mock_ci.expect_gh("auth", "setup-git")
    result = mock_ci.submit("/ci cleanup apply")
    assert mock_ci.refs().splitlines() == [f"dev {rev}", f"main {rev}"]
    assert {item["name"]: item["status"] for item in result["result"]["branches"]}[
        "topic"
    ] == "deleted"


@pytest.mark.parametrize("case", ["current", "stale", "protected"])
def test_targeted_cleanup_command(mock_ci, case):
    """commands-03, sys03-10: Apply only an explicitly reviewed topic ref.

    Scenario:
    - Supply three local refs with no merged or open PR.
    - Request preview and apply for an unmerged topic at its current or stale SHA,
      or for the protected DEV branch.
    - Only the exact current topic can be removed; preview never changes a ref.
    """
    repo, rev = mock_ci.repository, mock_ci.revision
    target = "dev" if case == "protected" else "topic"
    requested = "b" * 40 if case == "stale" else rev
    mock_ci.expect_gh(
        "api", f"repos/{repo}", response={"full_name": repo, "default_branch": "main"}
    )
    mock_ci.expect_gh(
        "api",
        f"repos/{repo}/branches?per_page=100&page=1",
        response=[
            {"name": name, "commit": {"sha": rev}, "protected": False}
            for name in ("main", "dev", "topic")
        ],
    )
    mock_ci.expect_gh("api", f"repos/{repo}/pulls?state=all&per_page=100&page=1", response=[])
    before = mock_ci.refs()
    command = f"/ci cleanup branch {target} {requested}"
    status = "success" if case == "current" else "failed"
    preview = mock_ci.submit(f"{command} preview", status=status)
    assert mock_ci.refs() == before
    if case == "current":
        assert preview["result"]["branches"][0]["status"] == "eligible"
        mock_ci.expect_gh("auth", "setup-git")
    result = mock_ci.submit(f"{command} apply", status=status)
    if case == "current":
        assert mock_ci.refs().splitlines() == [f"dev {rev}", f"main {rev}"]
        assert result["result"]["branches"][0]["status"] == "deleted"
    else:
        expected = "revision changed" if case == "stale" else "Targeted cleanup refused"
        assert expected in preview["error"] and expected in result["error"]
        assert mock_ci.refs() == before
        assert ("auth", "setup-git") not in mock_ci.gh_calls


def test_unauthorized_command_cannot_change_repository(mock_ci):
    """Reject an owner-only command before any external request.

    Scenario:
    - Submit /ci cleanup apply as sender ID 7, while the repository owner is ID 42.
    - Expect exit 1 and an error in the saved command report.
    - Expect no GitHub request or native job and all original Git refs unchanged.
    """
    before = mock_ci.refs()
    result = mock_ci.submit("/ci cleanup apply", status="failed", authorized=False, reply=False)
    assert "owner" in result["error"]
    assert not mock_ci.gh_calls and not mock_ci.native_calls
    assert mock_ci.refs() == before


def test_timing_command(mock_ci):
    """Read the actual elapsed times from a simulated completed GitHub attempt.

    Scenario:
    - Supply run 42/1 with a job from 10:00:05 to 10:00:20 UTC.
    - Submit /ci timing 42 1 through the remote CLI.
    - Expect the exact attempt and job duration of 15 seconds in command.json.
    - No workflow is started and no Git ref changes.
    """
    base = f"repos/{mock_ci.repository}/actions/runs/42/attempts/1"
    mock_ci.expect_gh("api", base, response=mock_ci.completed_run())
    mock_ci.expect_gh(
        "api",
        base + "/jobs?per_page=100&page=1",
        response={
            "total_count": 1,
            "jobs": [
                {
                    "id": 7,
                    "name": "Build",
                    "conclusion": "success",
                    "started_at": "2026-01-01T10:00:05Z",
                    "completed_at": "2026-01-01T10:00:20Z",
                    "steps": [],
                }
            ],
        },
    )
    before = mock_ci.refs()
    result = mock_ci.submit("/ci timing 42 1")["result"]
    assert (result["run_id"], result["attempt"]) == (42, 1)
    assert result["jobs"][0]["duration_s"] == 15
    assert result["attempt_to_first_job_s"] == 5
    assert mock_ci.refs() == before and not mock_ci.native_calls


def test_store_and_publish_are_independent_commands(mock_ci):
    """commands-04, commands-06: Recover retained output and request Pages separately.

    Scenario:
    - Run one DEV job with a simulated native test result, then partition its real
      output into report and diagnostics ZIP artifacts.
    - Submit /ci build store 42 1 using simulated GitHub metadata and ZIP downloads.
    - Expect verified build/dev output with its test report, no new native run, and
      no change to source or Pages refs.
    - Submit /ci publish 42 1; expect a separate publication workflow request and
      no rewrite of the stored build.
    """
    output = mock_ci.build()
    mock_ci.retain_artifacts(output)
    repo, rev = mock_ci.repository, mock_ci.revision
    mock_ci.expect_gh("auth", "setup-git")
    mock_ci.expect_gh(
        "api", f"repos/{repo}/actions/runs/42/attempts/1", response=mock_ci.completed_run()
    )
    mock_ci.expect_gh("api", f"repos/{repo}/git/ref/heads/dev", response={"object": {"sha": rev}})
    before = mock_ci.refs().splitlines()
    result = mock_ci.submit("/ci build store 42 1")["result"]
    assert set(result["snapshots"]) == {"build/dev"}
    record = json.loads(mock_ci.git(mock_ci.remote, "show", "build/dev:record.json"))
    assert record["run_id"] == 42 and record["head_sha"] == rev
    assert record["build_evidence"] == record["output_evidence"] == "verified"
    assert record["build"]["tests"]["passed"] == 1
    assert "example" in mock_ci.git(
        mock_ci.remote, "show", "build/dev:output/ci-pytest/tests/result.xml"
    )
    assert [
        line for line in mock_ci.refs().splitlines() if not line.startswith("build/dev ")
    ] == before
    before_publish = mock_ci.refs()
    dispatch = mock_ci.expect_dispatch(
        "publication.yml", "main", {"operation": "publish", "run": "42", "attempt": "1"}
    )
    result = mock_ci.submit("/ci publish 42 1")["result"]
    assert result == {"run_id": 42, "attempt": 1, "state": "requested"}
    assert mock_ci.gh_calls.count(dispatch) == 1
    assert mock_ci.refs() == before_publish
    assert len(mock_ci.native_calls) == 1


def test_local_context_and_report_commands(mock_ci, capsys):
    """cli-01: Generate navigation and display an existing job without rebuilding.

    Scenario:
    - Use the committed mock checkout and run the local context command.
    - Expect the index to contain example.py and no native invocation.
    - Run one job, then report its existing output through the local CLI.
    - Expect a passing result displayed without running the native job again.
    """
    assert main(["context", "--root", str(mock_ci.checkout)]) == 0
    assert "example.py" in (mock_ci.checkout / "build/context/modules.yml").read_text()
    assert not mock_ci.native_calls
    output = mock_ci.build()
    assert main(["report", "--output", str(output)]) == 0
    assert "| Result | passed |" in capsys.readouterr().out
    assert len(mock_ci.native_calls) == 1


@pytest.mark.parametrize("mode", ["prepare", "draft"])
def test_release_command_from_retained_main_output(mock_ci, mode):
    """Prepare or draft a release through the owner command from retained MAIN output.

    Scenario:
    - Execute the fixture MAIN job with two version 0.1.0 wheels and one test report.
    - Stage its output locally, then retain it as separate GitHub artifacts.
    - Simulate a successful MAIN run and submit release prepare or draft for that SHA.
    - Expect the original two wheels and the appropriate report. Only draft may
      request release creation, after verifying an existing tag. Neither rebuilds.
    """
    repo, rev = mock_ci.repository, mock_ci.revision
    output = mock_ci.build(branch="main", request=".ci/main.yml")
    staged = mock_ci.root / "staged"
    assert main(["stage", "--source", str(output), "--output", str(staged), "--revision", rev]) == 0
    mock_ci.retain_artifacts(output)
    base = f"repos/{repo}/actions/runs/42/attempts/1"
    mock_ci.expect_gh("api", base, response=mock_ci.completed_run(branch="main"))
    mock_ci.expect_gh(
        "api",
        base + "/jobs?per_page=100",
        response={
            "total_count": 1,
            "jobs": [
                {
                    "name": "Build and test",
                    "id": 7,
                    "run_id": 42,
                    "run_attempt": 1,
                    "status": "completed",
                    "conclusion": "success",
                    "completed_at": "2026-01-01T10:00:20Z",
                    "steps": [
                        {"name": "Execute selected job", "conclusion": "success"},
                        {"name": "Store build and context", "conclusion": "success"},
                    ],
                }
            ],
        },
    )
    release = mock_ci.checkout / "build/commands/100-1/release"
    if mode == "draft":
        mock_ci.git(mock_ci.checkout, "tag", "v0.1.0", rev)
        mock_ci.expect_gh(
            "api",
            f"repos/{repo}/git/ref/tags/v0.1.0",
            response={"object": {"type": "commit", "sha": rev}},
        )
        notes = release.parent / "release-notes.md"
        assets = [
            str(release / "staged" / name)
            for name in (
                "products/ci/fixture-0.1.0-py3-none-any.whl",
                "products/library/fixture-0.1.0-py3-none-any.whl",
                "job.json",
                "stage.json",
                "manifest.json",
            )
        ]

        def create_draft():
            assert f"Verified MAIN commit: {rev}" in notes.read_text()
            assert all(
                (release / "staged" / name).is_file()
                for name in ("job.json", "stage.json", "manifest.json")
            )
            return b"https://github.com/owner/repo/releases/tag/v0.1.0\n"

        mock_ci.expect_gh(
            "release",
            "create",
            "v0.1.0",
            "--repo",
            repo,
            "--verify-tag",
            "--draft",
            "--notes-file",
            str(notes),
            *assets,
            response=create_draft,
        )
    result = mock_ci.submit(f"/ci release {mode} 42 1 {rev} v0.1.0")["result"]
    assert result["status"] == ("prepared" if mode == "prepare" else "draft")
    assert result["revision"] == rev and len(result["wheels"]) == 2
    for name in result["wheels"]:
        assert (release / "staged" / name).read_bytes() == (staged / name).read_bytes()
    assert json.loads((release / "release.json").read_text()) == result
    assert len(mock_ci.native_calls) == 1
    writes = [call for call in mock_ci.gh_calls if call[:2] == ("release", "create")]
    assert len(writes) == int(mode == "draft")
    if mode == "draft":
        assert result["release_url"] == "https://github.com/owner/repo/releases/tag/v0.1.0"
