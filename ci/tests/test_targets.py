"""Exercise configuration, target selection and real shallow candidate checkout."""

import subprocess
from pathlib import Path

import pytest

from ci.ci_tools.adapters.targets import resolve
from ci.ci_tools.model import BuildRequest, Scope, Task
from ci.ci_tools.planning.targets import load, select
from ci.ci_tools.planning.policy import LIBRARY_TASKS, DOCS_TASKS

CONFIG = Path(__file__).resolve().parents[1].joinpath("build.yml").read_text()


@pytest.mark.parametrize("old,new", [
    ("  pr:\n", "  pr:\n    unknown: yes\n"),
    ("    build: affected", "    build: none"),
    ("    build: affected", "    build: affected\n    build: full"),
    ("pull_request_dev: pr", "pull_request_dev: unknown"),
    ("environment: test", "environment: main"),
    ("documentation: changed", "documentation: none"),
    ("publish: none", "publish: !!python/object:builtins.object {}"),
])
def test_invalid_config(old, new):
    with pytest.raises(ValueError):
        load(CONFIG.replace(old, new, 1))


@pytest.mark.parametrize("name,path,expected", [
    ("pr", "src/demo_library/example.py", LIBRARY_TASKS),
    ("pr", "ci/docs/index.md", DOCS_TASKS),
    ("pr", "README.md", ()),
    ("pr", "ci/ci_tools/model.py", tuple(Task)[:-1]),
    ("pr-full", "README.md", tuple(Task)),
    ("pr-docs", "src/demo_library/example.py", DOCS_TASKS),
    ("library", "ci/docs/index.md", LIBRARY_TASKS),
])
def test_targets(name, path, expected):
    assert select(load(CONFIG).targets[name], BuildRequest(Scope.CHANGED, (path,))).tasks == expected


def git(root, *args):
    return subprocess.check_output(["git", *args], cwd=root, stderr=subprocess.PIPE).decode().strip()


@pytest.mark.parametrize("change_config", [False, True])
def test_real_shallow_candidate_uses_base_config(tmp_path, change_config):
    origin = tmp_path / "origin"
    origin.mkdir()
    git(origin, "init", "-b", "dev")
    git(origin, "config", "user.name", "Test")
    git(origin, "config", "user.email", "test@example.invalid")
    (origin / "ci").mkdir()
    (origin / "ci/build.yml").write_text(CONFIG)
    git(origin, "add", ".")
    git(origin, "commit", "-m", "base")
    base = git(origin, "rev-parse", "HEAD")
    git(origin, "switch", "-c", "topic")
    (origin / "src").mkdir()
    (origin / "src/example.py").write_text("changed")
    if change_config:
        (origin / "ci/build.yml").write_text(CONFIG.replace("pull_request_dev: pr", "pull_request_dev: pr-full"))
    git(origin, "add", ".")
    git(origin, "commit", "-m", "topic")
    source = git(origin, "rev-parse", "HEAD")
    git(origin, "switch", "dev")
    git(origin, "merge", "--no-ff", "-m", "candidate", "topic")
    revision = git(origin, "rev-parse", "HEAD")
    git(tmp_path, "clone", "--depth", "2", "--branch", "dev", origin.as_uri(), "shallow")
    root = tmp_path / "shallow"
    assert git(root, "rev-parse", "--is-shallow-repository") == "true"
    env = {"GITHUB_EVENT_NAME": "pull_request", "GITHUB_BASE_REF": "dev",
           "GITHUB_SHA": revision, "PR_BASE_SHA": base, "PR_HEAD_SHA": source}
    _, selected, metadata = resolve(root, revision, env, "auto")
    assert selected.tasks == (tuple(Task) if change_config else LIBRARY_TASKS)
    assert metadata["target"] == ("pr-config-verification" if change_config else "pr")
    env["PR_HEAD_SHA"] = base
    _, selected, metadata = resolve(root, revision, env, "auto")
    assert selected.tasks == tuple(Task)
    assert metadata["target"] == "pr-comparison-fallback"


def test_integrated_default(tmp_path):
    (tmp_path / "ci").mkdir()
    (tmp_path / "ci/build.yml").write_text(CONFIG)
    _, selected, evidence = resolve(tmp_path, "revision", {"GITHUB_EVENT_NAME": "push",
                                  "GITHUB_REF_NAME": "dev"}, "auto")
    assert selected.tasks == tuple(Task)
    assert evidence["target"] == "dev"
    assert evidence["publication_state"] == "planned only"
