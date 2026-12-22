"""Test branch cleanup policy and actual Git deletion against a local remote.

---
kind: tests
component: cleanup
purpose: "Test branch cleanup policy and actual Git deletion against a local remote."
context:
  architecture: ci/docs/architecture/execution.md
  requirements: ci/docs/requirements/cleanup.yml
---
"""

import subprocess
from unittest.mock import patch

import pytest

from ci.ci_tools.adapters.cleanup import cleanup_cli, delete_branch, pages
from ci.ci_tools.planning.cleanup import BranchDecision, cleanup_plan

REPO = "owner/repo"


def branch(name, sha="a", protected=False):
    return {"name": name, "commit": {"sha": sha}, "protected": protected}


def pull(name, sha="a", state="closed", merged=True, target="dev", repo=REPO):
    return {"number": 1, "state": state, "merged_at": "date" if merged else None,
            "head": {"ref": name, "sha": sha, "repo": {"full_name": repo}},
            "base": {"ref": target, "repo": {"full_name": REPO}}}


@pytest.mark.parametrize("name,sha,protected,prs,eligible", [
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
])
def test_policy(name, sha, protected, prs, eligible):
    (decision,) = cleanup_plan(REPO, "default", [branch(name, sha, protected)], prs)
    assert decision.eligible is eligible


def test_pagination():
    with patch("ci.ci_tools.adapters.cleanup.gh_json", side_effect=[[{}] * 100, [{}]]) as api:
        assert len(pages("repos/owner/repo/pulls?state=all")) == 101
        assert api.call_count == 2


def test_preview_never_deletes(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    decision = BranchDecision("topic", "a", True, "merged", 1)
    with patch("ci.ci_tools.adapters.cleanup.inspect", return_value=(decision,)), \
         patch("ci.ci_tools.adapters.cleanup.delete_branch") as delete:
        assert cleanup_cli(["--repo", REPO]) == 0
        delete.assert_not_called()
    assert len(list(tmp_path.glob("build/commands/*/cleanup.json"))) == 1


def git(root, *args):
    return subprocess.check_output(["git", *args], cwd=root, stderr=subprocess.PIPE).decode().strip()


def test_git_lease_protects_advanced_branch(tmp_path):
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


@pytest.mark.parametrize("old,protected,active,valid,eligible", [
    (True, False, False, True, True),
    (False, False, False, True, False),
    (True, True, False, True, False),
    (True, False, True, True, False),
    (True, False, False, False, False),
])
def test_explicit_run_retention(old, protected, active, valid, eligible):
    """cleanup-01: expire only verified old run snapshots using the observed ref SHA."""
    import base64
    import json
    from datetime import datetime, timedelta, timezone
    from ci.ci_tools.adapters.cleanup import inspect

    name, sha = "runs/42-1", "a" * 40
    record = {"schema_version": 1, "repository": REPO, "run_id": 42 if valid else 7,
              "attempt": 1, "updated_at": (datetime.now(timezone.utc) -
                                         timedelta(days=31 if old else 1)).isoformat()}
    content = base64.b64encode(json.dumps(record).encode()).decode()
    commit = {"sha": sha, "parents": [], "commit": {"message": f"Update {name} snapshot"}}
    pulls = [pull(name, state="open", merged=False)] if active else []
    with patch("ci.ci_tools.adapters.cleanup.pages",
               side_effect=[[branch(name, sha, protected)], pulls]), \
         patch("ci.ci_tools.adapters.cleanup.gh_json", side_effect=[
             {"full_name": REPO, "default_branch": "main"}, commit,
             {"encoding": "base64", "content": content}]):
        (decision,) = inspect(REPO)
    assert decision.eligible is eligible
    assert decision.sha == sha
