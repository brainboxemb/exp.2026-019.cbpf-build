"""Check event selection with real Git history and controlled failures.

---
kind: tests
component: changes
purpose: "Check event selection with real Git history and controlled failures."
context:
  architecture: ci/docs/architecture/execution.md
---
"""

import subprocess
from unittest.mock import patch

import pytest

from ci.ci_tools.adapters.changes import select_request
from ci.ci_tools.model import Scope, Task
from ci.ci_tools.planning.planner import plan
from ci.ci_tools.planning.policy import DOCS_TASKS, LIBRARY_TASKS


def git(root, *args):
    return subprocess.check_output(["git", *args], cwd=root, stderr=subprocess.PIPE).decode().strip()


@pytest.mark.parametrize("path, expected", [
    ("src/demo_library/example.py", LIBRARY_TASKS + DOCS_TASKS),
    ("ci/docs/index.md", DOCS_TASKS),
    ("README.md", ()),
    ("ci/ci_tools/model.py", tuple(Task)),
])
def test_real_candidate_diff(tmp_path, path, expected):
    git(tmp_path, "init", "-b", "dev")
    git(tmp_path, "config", "user.name", "Test")
    git(tmp_path, "config", "user.email", "test@example.invalid")
    (tmp_path / "initial.txt").write_text("initial")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-m", "base")
    base = git(tmp_path, "rev-parse", "HEAD")
    git(tmp_path, "switch", "-c", "topic")
    target = tmp_path / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("changed")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-m", "topic")
    source = git(tmp_path, "rev-parse", "HEAD")
    git(tmp_path, "switch", "dev")
    git(tmp_path, "merge", "--no-ff", "-m", "candidate", "topic")
    revision = git(tmp_path, "rev-parse", "HEAD")
    env = {"GITHUB_EVENT_NAME": "pull_request", "GITHUB_BASE_REF": "dev",
           "GITHUB_SHA": revision, "PR_BASE_SHA": base, "PR_HEAD_SHA": source}

    request, evidence = select_request(tmp_path, revision, env)
    assert request.scope == Scope.CHANGED
    assert request.changed_paths == (path,)
    assert plan(request).tasks == expected
    assert evidence["comparison_base"] == base
    assert evidence["comparison_head"] == revision

    env["PR_HEAD_SHA"] = base
    fallback, evidence = select_request(tmp_path, revision, env)
    assert fallback.scope == Scope.ALL
    assert "parents differ" in evidence["selection_reason"]


@pytest.mark.parametrize("env", [
    {},
    {"GITHUB_EVENT_NAME": "push"},
    {"GITHUB_EVENT_NAME": "pull_request", "GITHUB_BASE_REF": "main"},
    {"GITHUB_EVENT_NAME": "pull_request", "GITHUB_BASE_REF": "dev"},
])
def test_full_selection_does_not_call_git(tmp_path, env):
    with patch("ci.ci_tools.adapters.changes.subprocess.check_output") as run:
        request, evidence = select_request(tmp_path, "revision", env)
    assert request.scope == Scope.ALL
    assert evidence["selection_reason"]
    run.assert_not_called()


def test_git_diff_failure_runs_all(tmp_path):
    env = {"GITHUB_EVENT_NAME": "pull_request", "GITHUB_BASE_REF": "dev",
           "GITHUB_SHA": "revision", "PR_BASE_SHA": "base", "PR_HEAD_SHA": "source"}
    with patch("ci.ci_tools.adapters.changes.subprocess.check_output",
               side_effect=[b"base source", subprocess.CalledProcessError(1, "git")]):
        request, evidence = select_request(tmp_path, "revision", env)
    assert request.scope == Scope.ALL
    assert evidence["selection_reason"] == "Git comparison unavailable"
