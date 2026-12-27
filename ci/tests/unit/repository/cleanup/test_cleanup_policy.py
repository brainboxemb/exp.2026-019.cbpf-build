"""
---
kind: tests
component: cleanup
purpose: Check branch deletion eligibility without contacting GitHub or Git.
tests: [ci/ci_tools/repository/cleanup/policy.py]
context:
  architecture: ci/docs/architecture/execution.md
---
"""

# Supply branch and pull-request lists directly to cleanup_plan. Check the
# automatic and explicit deletion decisions; no subprocess or remote is used.

import pytest

from ci.ci_tools.repository.cleanup.policy import cleanup_plan
from ci.tests.support.repository import REPO, REV, branch, pull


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
    """cleanup-02: Keep unsafe automatic candidates even if a PR exists."""
    (decision,) = cleanup_plan(REPO, "default", [branch(name, sha, protected)], prs)
    assert decision.eligible is eligible


@pytest.mark.parametrize(
    "prs", [[], [pull("obsolete", REV, merged=False)], [pull("obsolete", REV)]]
)
def test_targeted_cleanup_selects_only_reviewed_branch(prs):
    """cleanup-03: Select only the requested branch, including unmerged work."""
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
    """cleanup-03: Refuse permanent, generated, protected, active and stale refs."""
    with pytest.raises(ValueError):
        cleanup_plan(REPO, "default", [branch(name, sha, protected)], prs, target=(name, expected))


def test_targeted_cleanup_refuses_missing_branch():
    """cleanup-03: Missing target cannot select a different eligible branch."""
    with pytest.raises(ValueError, match="does not exist"):
        cleanup_plan(
            REPO, "main", [branch("other", REV)], [pull("other", REV)], target=("missing", REV)
        )


@pytest.mark.parametrize("name", ["run", "build123"])
def test_explicit_legacy_retirement(name):
    """cleanup-01: Retire only the exact reviewed obsolete ref."""
    (decision,) = cleanup_plan(REPO, "main", [branch(name, REV)], [], target=(name, REV))
    assert decision.eligible and decision.sha == REV
    (decision,) = cleanup_plan(REPO, "main", [branch(name, REV)], [])
    assert not decision.eligible
    with pytest.raises(ValueError):
        cleanup_plan(REPO, "main", [branch(name, REV)], [], target=(name, "b" * 40))
