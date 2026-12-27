"""
---
kind: tests
component: cleanup
purpose: "Test branch cleanup policy and actual Git deletion against a local remote."
tests:
  - ci/ci_tools/repository/cleanup/operation.py
  - ci/ci_tools/repository/cleanup/policy.py
context:
  architecture: ci/docs/architecture/execution.md
  requirements: ci/docs/design/cleanup.yml
---
"""

# Simulate GitHub branch and PR inventories, and run cleanup against local Git refs.
# Check eligibility, preview, exact-SHA deletion, refusal of protected or changed
# branches, and the saved outcome of each operation. No remote GitHub ref is modified.

import json
import subprocess
from datetime import UTC
from unittest.mock import patch

import pytest

from ci.ci_tools.cli import main
from ci.ci_tools.reporting.recorder import RunRecorder
from ci.ci_tools.repository.cleanup.operation import (
    CleanupOperation,
    cleanup,
    delete_branch,
    pages,
)
from ci.ci_tools.repository.cleanup.policy import BranchDecision, cleanup_plan

REPO = "owner/repo"


def branch(name, sha="a", protected=False):
    return {"name": name, "commit": {"sha": sha}, "protected": protected}


def pull(name, sha="a", state="closed", merged=True, target="dev", repo=REPO):
    return {
        "number": 1,
        "state": state,
        "merged_at": "date" if merged else None,
        "head": {"ref": name, "sha": sha, "repo": {"full_name": repo}},
        "base": {"ref": target, "repo": {"full_name": REPO}},
    }


@pytest.mark.parametrize(
    "name,sha,protected,prs,eligible",
    [
        ("topic", "a", False, [pull("topic")], True),
        ("topic", "b", False, [pull("topic")], False),
        ("topic", "a", False, [pull("topic", merged=False)], False),
        ("topic", "a", False, [pull("topic", repo="fork/repo")], False),
        ("topic", "a", False, [pull("topic", target="main")], False),
        ("topic", "a", False, [pull("topic"), pull("topic", state="open", merged=False)], False),
        ("topic", "a", False, [pull("topic"), pull("other", state="open", target="topic")], False),
        ("topic", "a", True, [pull("topic")], False),
        ("dev", "a", False, [pull("dev")], False),
        ("main", "a", False, [pull("main")], False),
        ("commands", "a", False, [pull("commands")], False),
        ("build", "a", False, [pull("build")], False),
        ("run", "a", False, [pull("run")], False),
        ("runs/42-1", "a", False, [pull("runs/42-1")], False),
        ("gh-pages", "a", False, [pull("gh-pages")], False),
        ("doc/main", "a", False, [pull("doc/main")], False),
        ("doc/dev", "a", False, [pull("doc/dev")], False),
        ("default", "a", False, [pull("default")], False),
        ("unmerged", "a", False, [], False),
    ],
)
def test_policy(name, sha, protected, prs, eligible):
    """cleanup-02: Keep unsafe automatic candidates even if a PR exists.

    Scenario:
    - Start with a topic whose exact SHA is merged into DEV, then vary the SHA, PR state, source
      repository, target, active PR relationship, branch protection or permanent/generated branch
      name.
    - Ask cleanup_plan for each branch inventory.
    - Expect eligible only for the exact merged topic, not unsafe or unmerged branches.
    """
    (decision,) = cleanup_plan(REPO, "default", [branch(name, sha, protected)], prs)
    assert decision.eligible is eligible


def test_pagination():
    """cleanup-01: Read the complete paginated pull request inventory.

    Scenario:
    - Mock GitHub PR pages containing 100 items then one item.
    - Read the complete PR inventory.
    - Expect 101 entries and two API requests.
    """
    with patch(
        "ci.ci_tools.repository.cleanup.operation.gh_json", side_effect=[[{}] * 100, [{}]]
    ) as api:
        assert len(pages("repos/owner/repo/pulls?state=all")) == 101
        assert api.call_count == 2


def git(root, *args):
    return (
        subprocess.check_output(["git", *args], cwd=root, stderr=subprocess.PIPE).decode().strip()
    )


def test_git_lease_protects_advanced_branch(tmp_path):
    """cleanup-04: A real Git lease prevents deletion of a changed head.

    Scenario:
    - Create a local bare remote with topic at a first commit, then push a second commit.
    - Attempt delete_branch using the first SHA; expect Git failure and the second SHA still
      present.
    - Repeat using the second SHA and expect topic to be removed.
    """
    remote = tmp_path / "remote.git"
    work = tmp_path / "work"
    work.mkdir()
    git(tmp_path, "init", "--bare", str(remote))
    git(work, "init", "-b", "main")
    git(work, "config", "user.name", "Test")
    git(work, "config", "user.email", "test@example.invalid")
    git(work, "commit", "--allow-empty", "-m", "first")
    first = git(work, "rev-parse", "HEAD")
    git(work, "push", str(remote), "HEAD:refs/heads/topic")
    git(work, "commit", "--allow-empty", "-m", "second")
    second = git(work, "rev-parse", "HEAD")
    git(work, "push", str(remote), "HEAD:refs/heads/topic")
    # The stale decision cannot remove new, unmerged work.
    with pytest.raises(subprocess.CalledProcessError):
        delete_branch(str(remote), BranchDecision("topic", first, True, "merged", 1))
    assert git(work, "ls-remote", str(remote), "refs/heads/topic").split()[0] == second
    delete_branch(str(remote), BranchDecision("topic", second, True, "merged", 2))
    assert git(work, "ls-remote", str(remote), "refs/heads/topic") == ""


@pytest.mark.parametrize(
    "old,protected,active,valid,eligible",
    [
        (True, False, False, True, True),
        (False, False, False, True, True),
        (True, True, False, True, False),
        (True, False, True, True, False),
        (True, False, False, False, False),
    ],
)
def test_explicit_run_retention(old, protected, active, valid, eligible):
    """cleanup-01: Select verified retired run snapshots without bypassing protection.

    Scenario:
    - Mock runs/42-1 with a parentless generated commit and matching record, varying age (1 or 31
      days), protection, active PR and record run ID.
    - Inspect cleanup eligibility.
    - Expect valid retired snapshots at either age to be eligible unless protected or active;
      reject mismatched run ID and retain the inspected SHA.
    """
    import base64
    from datetime import datetime, timedelta

    from ci.ci_tools.repository.cleanup.operation import inspect

    name, sha = "runs/42-1", "a" * 40
    record = {
        "schema_version": 1,
        "repository": REPO,
        "run_id": 42 if valid else 7,
        "attempt": 1,
        "updated_at": (datetime.now(UTC) - timedelta(days=31 if old else 1)).isoformat(),
    }
    content = base64.b64encode(json.dumps(record).encode()).decode()
    commit = {"sha": sha, "parents": [], "commit": {"message": f"Update {name} snapshot"}}
    pulls = [pull(name, state="open", merged=False)] if active else []
    with (
        patch(
            "ci.ci_tools.repository.cleanup.operation.pages",
            side_effect=[[branch(name, sha, protected)], pulls],
        ),
        patch(
            "ci.ci_tools.repository.cleanup.operation.gh_json",
            side_effect=[
                {"full_name": REPO, "default_branch": "main"},
                commit,
                {"encoding": "base64", "content": content},
            ],
        ),
    ):
        (decision,) = inspect(REPO)
    assert decision.eligible is eligible
    assert decision.sha == sha


REV = "a" * 40


@pytest.mark.parametrize(
    "prs", [[], [pull("obsolete", REV, merged=False)], [pull("obsolete", REV)]]
)
def test_targeted_cleanup_selects_only_reviewed_branch(prs):
    """cleanup-03: Select only the requested branch, including unmerged work.

    Scenario:
    - Supply obsolete and other at REV, with obsolete having no PR, a closed unmerged PR or a
      merged PR.
    - Request targeted cleanup of obsolete at REV.
    - Expect only obsolete eligible at that SHA; without a merged PR expect the explicit discard
      reason.
    """
    branches = [branch("obsolete", REV), branch("other", REV)]
    pulls = prs + [pull("other", REV)]
    (decision,) = cleanup_plan(REPO, "main", branches, pulls, target=("obsolete", REV))
    assert decision.name == "obsolete" and decision.sha == REV and decision.eligible
    if not prs or not prs[0]["merged_at"]:
        assert "explicit discard" in decision.reason


@pytest.mark.parametrize(
    "name,sha,protected,prs,expected",
    [
        ("main", REV, False, [], REV),
        ("dev", REV, False, [], REV),
        ("commands", REV, False, [], REV),
        ("default", REV, False, [], REV),
        ("build", REV, False, [], REV),
        ("build/dev", REV, False, [], REV),
        ("build/main", REV, False, [], REV),
        ("build/pr-1", REV, False, [], REV),
        ("doc/pr-1", REV, False, [], REV),
        ("run", REV, True, [], REV),
        ("build123", REV, True, [], REV),
        ("doc/main", REV, False, [], REV),
        ("doc/dev", REV, False, [], REV),
        ("gh-pages", REV, False, [], REV),
        ("runs/42-1", REV, False, [], REV),
        ("topic", REV, True, [], REV),
        ("topic", REV, False, [pull("topic", REV, state="open", merged=False)], REV),
        ("topic", REV, False, [pull("other", REV, state="open", target="topic")], REV),
        ("topic", REV, False, [], "b" * 40),
        ("topic", REV, False, [], "short"),
    ],
)
def test_targeted_cleanup_refuses_unsafe_requests(name, sha, protected, prs, expected):
    """cleanup-03: Refuse permanent, generated, protected, active and stale refs.

    Scenario:
    - Request targeted cleanup of a permanent, generated, protected or active branch, or a topic
      with changed or malformed expected SHA.
    - Pass the branch inventory and requested target to cleanup_plan.
    - Expect ValueError for every unsafe request.
    """
    with pytest.raises(ValueError):
        cleanup_plan(REPO, "default", [branch(name, sha, protected)], prs, target=(name, expected))


def test_targeted_cleanup_refuses_missing_branch():
    """cleanup-03: Missing target cannot select a different eligible branch.

    Scenario:
    - Provide only an eligible other branch, but request missing at REV.
    - Call cleanup_plan.
    - Expect ValueError saying the target does not exist.
    """
    with pytest.raises(ValueError, match="does not exist"):
        cleanup_plan(
            REPO, "main", [branch("other", REV)], [pull("other", REV)], target=("missing", REV)
        )


@pytest.mark.parametrize("apply", [False, True])
def test_local_targeted_cleanup(tmp_path, monkeypatch, apply):
    """sys03-07: The local CLI previews or applies only the explicitly selected ref.

    Scenario:
    - Mock inspection returning eligible obsolete at REV and replace deletion with a recorder.
    - Run local cleanup --branch obsolete REV with and without --apply.
    - Expect exit 0, inspection of exactly the supplied target, and a deletion call only for apply.
    """
    monkeypatch.chdir(tmp_path)
    decision = BranchDecision("obsolete", REV, True, "explicit discard")
    with (
        patch(
            "ci.ci_tools.repository.cleanup.operation.inspect", return_value=(decision,)
        ) as inspect,
        patch("ci.ci_tools.repository.cleanup.operation.delete_branch") as delete,
    ):
        argv = ["cleanup", "--repo", REPO, "--branch", "obsolete", REV]
        assert main(argv + (["--apply"] if apply else [])) == 0
    inspect.assert_called_once_with(REPO, target=("obsolete", REV))
    assert delete.call_count == int(apply)


@pytest.mark.parametrize("state,eligible", [("open", False), ("closed", True)])
def test_closed_pr_build_cleanup(state, eligible):
    """cleanup-01: Build output for closed PRs is removable only after snapshot verification.

    Scenario:
    - Mock build/pr-1 with a parentless snapshot commit and matching repository/target record, with
      its PR open or closed.
    - Inspect cleanup candidates.
    - Expect eligibility only for the closed PR.
    """
    import base64

    from ci.ci_tools.repository.cleanup.operation import inspect

    name, sha = "build/pr-1", "a" * 40
    record = {"schema_version": 1, "repository": REPO, "target": name}
    commit = {"sha": sha, "parents": [], "commit": {"message": f"Update {name} snapshot"}}
    payload = {
        "encoding": "base64",
        "content": base64.b64encode(json.dumps(record).encode()).decode(),
    }
    with (
        patch(
            "ci.ci_tools.repository.cleanup.operation.pages",
            side_effect=[[branch(name, sha)], [pull("topic", state=state)]],
        ),
        patch(
            "ci.ci_tools.repository.cleanup.operation.gh_json",
            side_effect=[{"full_name": REPO, "default_branch": "main"}, commit, payload],
        ),
    ):
        (decision,) = inspect(REPO)
    assert decision.eligible is eligible


@pytest.mark.parametrize("name", ["run", "build123"])
def test_explicit_legacy_retirement(name):
    """cleanup-01: Retire only the exact reviewed obsolete ref.

    Scenario:
    - Supply a legacy run or build123 ref at REV.
    - Request exact targeted cleanup; expect eligible. Preview automatic cleanup; expect
      ineligible.
    - Request targeted cleanup at a different SHA; expect ValueError.
    """
    (decision,) = cleanup_plan(REPO, "main", [branch(name, REV)], [], target=(name, REV))
    assert decision.eligible and decision.sha == REV
    (decision,) = cleanup_plan(REPO, "main", [branch(name, REV)], [])
    assert not decision.eligible
    with pytest.raises(ValueError):
        cleanup_plan(REPO, "main", [branch(name, REV)], [], target=(name, "b" * 40))


@pytest.mark.parametrize(
    "state,protected,valid,eligible",
    [
        ("open", False, True, False),
        ("closed", False, True, True),
        ("closed", True, True, False),
        ("closed", False, False, False),
    ],
)
def test_closed_pr_doc_cleanup(state, protected, valid, eligible):
    """cleanup-01: Keep open and protected PR docs; delete only generated closed PR docs.

    Scenario:
    - Mock doc/pr-1 with a generated commit and manifest, varying PR open/closed, protection and
      repository identity in the commit message.
    - Inspect eligibility.
    - Expect removal only for a closed, unprotected snapshot with matching repository.
    """
    from ci.ci_tools.repository.cleanup.operation import inspect

    name, sha = "doc/pr-1", "a" * 40
    message = f"Update {name} snapshot\n\nRepository: {REPO if valid else 'other/repo'}"
    commit = {"sha": sha, "parents": [], "commit": {"message": message}}
    payload = {"type": "file", "encoding": "base64", "content": "e30="}
    with (
        patch(
            "ci.ci_tools.repository.cleanup.operation.pages",
            side_effect=[[branch(name, sha, protected)], [pull("topic", state=state)]],
        ),
        patch(
            "ci.ci_tools.repository.cleanup.operation.gh_json",
            side_effect=[{"full_name": REPO, "default_branch": "main"}, commit, payload],
        ),
    ):
        (decision,) = inspect(REPO)
    assert decision.eligible is eligible


def test_cleanup_reports_actual_deletion_outcomes(tmp_path):
    """cleanup-04, sys03-08: Report failed, successful and kept branches without hiding failures.

    Scenario:
    - Mock three decisions: eligible failed, eligible removed and protected kept. Simulate a stale
      lease for the first deletion and success for the second.
    - Apply cleanup.
    - Expect statuses failed/deleted/kept, the actual stale lease error, and deletion attempted
      only for the two eligible branches.
    """
    decisions = (
        BranchDecision("failed", REV, True, "merged"),
        BranchDecision("removed", REV, True, "merged"),
        BranchDecision("kept", REV, False, "protected"),
    )
    recorder = RunRecorder(tmp_path / "run")
    with (
        patch("ci.ci_tools.repository.cleanup.operation.inspect", return_value=decisions),
        patch(
            "ci.ci_tools.repository.cleanup.operation.delete_branch",
            side_effect=[ValueError("stale lease"), None],
        ) as delete,
    ):
        result = cleanup(REPO, recorder, apply=True)
    assert [item["status"] for item in result["branches"]] == ["failed", "deleted", "kept"]
    assert result["errors"] == ["failed: stale lease"]
    assert [call.args[1] for call in delete.call_args_list] == list(decisions[:2])


def test_cleanup_use_case(tmp_path, monkeypatch, capsys):
    """uc03-04, cleanup-04: Preview and apply actual eligible Git ref changes.

    Scenario:
    - Create local Git refs main, dev, merged, unmerged, active and protected; mock GitHub
      inventory from those refs and a merged/active PR.
    - Run actual CLI preview, apply, refused targeted applies for protected/permanent/active refs,
      and targeted discard of unmerged at its SHA.
    - Expect preview changes nothing, automatic apply deletes only merged, refusals leave refs
      unchanged and explicit discard deletes only unmerged. Each cleanup.json must equal the
      printed report.
    """
    remote = tmp_path / "remote.git"
    work = tmp_path / "work"
    work.mkdir()
    git(tmp_path, "init", "--bare", str(remote))
    git(work, "init", "-b", "main")
    git(work, "config", "user.name", "Test")
    git(work, "config", "user.email", "test@example.invalid")
    git(work, "commit", "--allow-empty", "-m", "source")
    sha = git(work, "rev-parse", "HEAD")
    initial = {"main", "dev", "merged", "unmerged", "active", "protected"}
    git(work, "push", str(remote), *(f"HEAD:refs/heads/{name}" for name in sorted(initial)))
    pulls = [pull("merged", sha), pull("active", sha, state="open", merged=False)]

    def refs():
        return set(
            git(remote, "for-each-ref", "--format=%(refname:short)", "refs/heads").splitlines()
        )

    def api(command, endpoint):
        assert command == "api"
        if endpoint == f"repos/{REPO}":
            return {"full_name": REPO, "default_branch": "main"}
        if endpoint == f"repos/{REPO}/branches?per_page=100&page=1":
            return [branch(name, sha, protected=name == "protected") for name in sorted(refs())]
        if endpoint == f"repos/{REPO}/pulls?state=all&per_page=100&page=1":
            return pulls
        pytest.fail(f"Unexpected API request: {endpoint}")

    def delete(url, decision):
        assert url == f"https://github.com/{REPO}.git"
        delete_branch(str(remote), decision)

    monkeypatch.chdir(work)
    monkeypatch.setattr("ci.ci_tools.repository.cleanup.operation.gh_json", api)
    monkeypatch.setattr("ci.ci_tools.repository.cleanup.operation.delete_branch", delete)

    def invoke(*args, expected=0):
        before = set(work.glob("build/commands/*/cleanup.json"))
        code = main(["cleanup", "--repo", REPO, *args])
        report = json.loads(capsys.readouterr().out)
        assert code == expected, report
        (saved,) = set(work.glob("build/commands/*/cleanup.json")) - before
        assert json.loads(saved.read_text()) == report
        return report

    preview = invoke()
    assert refs() == initial
    eligible = {row["name"] for row in preview["branches"] if row["status"] == "eligible"}
    assert eligible == {"merged"}
    applied = invoke("--apply")
    assert refs() == initial - {"merged"}
    deleted = {row["name"] for row in applied["branches"] if row["status"] == "deleted"}
    assert deleted == {"merged"}
    assert not applied["errors"]

    for name in ("main", "dev", "active", "protected"):
        refused = invoke("--apply", "--branch", name, sha, expected=1)
        assert "Targeted cleanup refused" in refused["errors"][0]
        assert refs() == initial - {"merged"}

    targeted = invoke("--apply", "--branch", "unmerged", sha)
    assert targeted["branches"][0]["status"] == "deleted"
    assert targeted["branches"][0]["reason"] == "explicit discard; no exact merged DEV PR"
    assert refs() == initial - {"merged", "unmerged"}


@pytest.mark.parametrize("name", ["build/pr-1", "doc/pr-1", "runs/42-1"])
@pytest.mark.parametrize("protection", ["default", "protected", "open"])
def test_protected_snapshot_never_needs_file_checks(name, protection):
    """cleanup-01: Protection takes precedence over every generated branch check.

    Scenario:
    - Mock a generated build/pr-1, doc/pr-1 or runs/42-1 ref that is default, protected or used by
      an open PR.
    - Inspect the branch.
    - Expect ineligible and no additional GitHub file/commit reads beyond the repository identity
      request.
    """
    from ci.ci_tools.repository.cleanup.operation import inspect

    default = name if protection == "default" else "main"
    pulls = [pull("topic")]
    if protection == "open":
        pulls.append(pull(name, state="open", merged=False))
    branches = [branch(name, REV, protected=protection == "protected")]
    with (
        patch("ci.ci_tools.repository.cleanup.operation.pages", side_effect=[branches, pulls]),
        patch(
            "ci.ci_tools.repository.cleanup.operation.gh_json",
            return_value={"full_name": REPO, "default_branch": default},
        ) as api,
    ):
        (decision,) = inspect(REPO)
    assert not decision.eligible
    assert api.call_count == 1


def test_cleanup_operation_checks_again_after_preview(tmp_path):
    """cleanup-03, cleanup-04: Apply cannot reuse a preview of a now-changed branch.

    Scenario:
    - Create a targeted operation for topic at REV. Mock inspection as eligible first, then changed
      revision on the next read.
    - Run preview followed by apply.
    - Expect eligible preview, ValueError on apply, two inspections and no deletion.
    """
    operation = CleanupOperation(REPO, RunRecorder(tmp_path / "run"), target=("topic", REV))
    with (
        patch(
            "ci.ci_tools.repository.cleanup.operation.inspect",
            side_effect=[
                (BranchDecision("topic", REV, True, "explicit discard"),),
                ValueError("Branch revision changed since request"),
            ],
        ) as inspect,
        patch("ci.ci_tools.repository.cleanup.operation.delete_branch") as delete,
    ):
        preview = operation.run(apply=False)
        assert preview["branches"][0]["status"] == "eligible"
        with pytest.raises(ValueError, match="revision changed"):
            operation.run(apply=True)
    assert inspect.call_count == 2
    delete.assert_not_called()
