"""
---
kind: test_support
component: repository-fixtures
purpose: Construct sample GitHub branch and pull-request records for cleanup tests.
subject: ci/tests
context:
  architecture: ci/docs/architecture/execution.md
---
"""

REPO = "owner/repo"
REV = "a" * 40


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
