"""Exercise configuration, target selection and real shallow candidate checkout.

---
kind: unit_tests
component: build-selection
purpose: Detect invalid configuration, incorrect task selection and unsafe PR fallback.
subject: ci/ci_tools/planning/targets.py
context:
  requirements: ci/docs/requirements/planning-targets.yml
  resolution: ci/ci_tools/adapters/targets.py
  design: ci/docs/architecture/execution.md#rules-for-task-selection
  verification: ci/docs/operations.md#run-the-tests
---
"""

import subprocess
from pathlib import Path

import pytest

from ci.ci_tools.adapters.targets import resolve
from ci.ci_tools.model import BuildRequest, Scope, Task
from ci.ci_tools.planning.targets import load, select
from ci.ci_tools.planning.policy import LIBRARY_TASKS, DOCS_TASKS

CONFIG = Path(__file__).resolve().parents[3].joinpath("build.yml").read_text()


@pytest.mark.parametrize("old,new", [
    ("  pr:\n", "  pr:\n    unknown: yes\n"),
    ("    build: affected", "    build: none"),
    ("    build: affected", "    build: affected\n    build: full"),
    ("pull_request_dev: pr", "pull_request_dev: unknown"),
    ("environment: test", "environment: main"),
    ("documentation: changed", "documentation: none"),
    ("publish: none", "publish: !!python/object:builtins.object {}"),
])
def test_invalid_config(old, new, record_case):
    """planning-targets-01: Reject malformed or policy-weakening target definitions before selection."""
    record_case("CASE_TARGET_INVALID_CONFIG")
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
    ("context", "ci/docs/index.md", ()),
    ("context", "src/demo_library/example.py", ()),
])
def test_targets(name, path, expected, record_case):
    """planning-targets-02: Select the exact independent task set, without adding unrelated work."""
    record_case("CASE_TARGET_TASK_SET")
    assert select(load(CONFIG).targets[name], BuildRequest(Scope.CHANGED, (path,))).tasks == expected


def git(root, *args):
    return subprocess.check_output(["git", *args], cwd=root, stderr=subprocess.PIPE).decode().strip()


@pytest.mark.parametrize("change_config", [False, True])
def test_real_shallow_candidate_uses_base_config(tmp_path, change_config, record_case):
    """adapters-targets-01: Distinguish trusted unchanged base policy from changed or invalid comparisons."""
    record_case("CASE_TARGET_BASE_POLICY")
    origin = tmp_path / "origin"
    origin.mkdir()
    git(origin, "init", "-b", "dev")
    git(origin, "config", "user.name", "Test")
    git(origin, "config", "user.email", "test@example.invalid")
    (origin / "build.yml").write_text(CONFIG)
    git(origin, "add", ".")
    git(origin, "commit", "-m", "base")
    base = git(origin, "rev-parse", "HEAD")
    git(origin, "switch", "-c", "topic")
    (origin / "src").mkdir()
    (origin / "src/example.py").write_text("changed")
    if change_config:
        (origin / "build.yml").write_text(CONFIG.replace("pull_request_dev: pr", "pull_request_dev: pr-full"))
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


def test_integrated_default(tmp_path, record_case):
    """adapters-targets-02: Select complete verification and planned publication for an integrated DEV push."""
    record_case("CASE_TARGET_DEV_DEFAULT")
    (tmp_path / "build.yml").write_text(CONFIG)
    _, selected, evidence = resolve(tmp_path, "revision", {"GITHUB_EVENT_NAME": "push",
                                  "GITHUB_REF_NAME": "dev"}, "auto")
    assert selected.tasks == tuple(Task)
    assert evidence["target"] == "dev"
    assert evidence["publication_state"] == "planned only"


def test_consumer_docs_do_not_build_ci_site():
    """planning-targets-03: root consumer docs do not trigger CI HTML generation."""
    target = load(CONFIG).targets["pr"]
    assert select(target, BuildRequest(Scope.CHANGED, ("docs/index.md",))).tasks == ()
    assert select(target, BuildRequest(Scope.CHANGED, ("ci/docs/index.md",))).tasks == DOCS_TASKS


def test_ci_test_selects_only_source_suites():
    """planning-targets-04: Test-only work never selects packaging, consumer work or HTML."""
    target = load(CONFIG).targets["ci-test"]
    assert select(target, BuildRequest(Scope.ALL)).tasks == (Task.CI_UNIT, Task.CI_BDD)


@pytest.mark.parametrize("old,new", [
    ("    build: ci-test\n    documentation: none", "    build: ci-test\n    documentation: full"),
    ("    build: ci-test\n    documentation: none\n    publish: none",
     "    build: ci-test\n    documentation: none\n    publish: report\n    environment: test"),
    ("pull_request_dev: pr", "pull_request_dev: ci-test"),
    ("push_dev: dev", "push_dev: ci-test"),
])
def test_ci_test_cannot_publish_or_replace_required_defaults(old, new):
    """planning-targets-01: Reject test-only targets that publish or weaken required checks."""
    with pytest.raises(ValueError):
        load(CONFIG.replace(old, new, 1))


def test_ci_test_resolves_without_publication(tmp_path):
    """adapters-targets-03: Explicit hosted test-only selection records no publication intent."""
    (tmp_path / "build.yml").write_text(CONFIG)
    env = {"GITHUB_ACTIONS": "true", "GITHUB_EVENT_NAME": "workflow_dispatch",
           "GITHUB_REF_NAME": "dev"}
    _, selected, metadata = resolve(tmp_path, "revision", env, "ci-test")
    assert selected.tasks == (Task.CI_UNIT, Task.CI_BDD)
    assert metadata["publication_policy"] == "none"
    assert metadata["publication_environment"] == ""
    assert metadata["publication_state"] == "not requested"
