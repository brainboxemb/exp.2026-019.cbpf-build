"""Verify the explicit scopes, affected-path rules and allowed merge routes.

---
kind: tests
component: planner
purpose: "Verify the explicit scopes, affected-path rules and allowed merge routes."
context:
  architecture: ci/docs/architecture/execution.md
---
"""

import pytest
from ci.ci_tools.model import BuildRequest, Scope, Task
from ci.ci_tools.planning.planner import plan
from ci.ci_tools.planning.policy import CI_TASKS, DOCS_TASKS, LIBRARY_TASKS, merge_method


@pytest.mark.parametrize("scope, paths, expected", [
    (Scope.ALL, (), tuple(Task)),
    (Scope.CI, (), CI_TASKS),
    (Scope.LIBRARY, (), LIBRARY_TASKS),
    (Scope.CHANGED, ("src/demo_library/__init__.py",), LIBRARY_TASKS + DOCS_TASKS),
    (Scope.DOCS, (), DOCS_TASKS),
    (Scope.CHANGED, ("ci/docs/index.md",), DOCS_TASKS),
    (Scope.CHANGED, ("ci/mkdocs.yml",), DOCS_TASKS),
    (Scope.CHANGED, ("ci/requirements-docs.txt",), DOCS_TASKS),
    (Scope.CHANGED, ("ci/ci_tools/model.py",), tuple(Task)),
    (Scope.CHANGED, ("README.md",), ()),
    (Scope.CHANGED, ("unknown",), tuple(Task)),
    (Scope.CHANGED, ("tests/test_library.py", "src/a.py"), LIBRARY_TASKS + DOCS_TASKS),
    (Scope.CHANGED, ("tests/test_library.py",), LIBRARY_TASKS),
])
def test_selection(scope, paths, expected):
    assert plan(BuildRequest(scope, paths)).tasks == expected


def test_merge_routes():
    assert merge_method("feature/initial-ci", "dev") == "squash"
    assert merge_method("dev", "main") == "merge"
    with pytest.raises(ValueError):
        merge_method("feature/initial-ci", "main")
