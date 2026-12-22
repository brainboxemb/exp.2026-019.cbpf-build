---
name: write-test
description: Add or change a test for a new contract, boundary or reproduced bug. Do not use for running tests alone.
metadata:
  author: brainboxemb
  version: "0.3.0"
  source: brainboxemb/exp.2026-020.python-project
  adapted_from: af2b4eeaafe7498704d696663a3059dffdf6c84c
---

# Write test

Provisional: not yet evaluated on real agent runs.

Paths and IDs: docs/documentation-spec.md §§2,3,5. Commands: CLAUDE.md.
- Use the owning product's existing test layout from CLAUDE.md. CI tests use ci/tests/<responsibility>/ and ci/tests/conftest.py; the example library uses tests/test_library.py.
- Read requirement first. Add only if an existing test would not detect the fault. Test observable behavior; parameterize equal intents. Use pytest.raises for contract errors. Do not assert private internals or incidental error text.

```python
def test_targets(name, path, expected, record_case):
    """planning-targets-02: select only the requested tasks."""
    record_case("CASE_TARGET_TASK_SET")
    assert select(load(CONFIG).targets[name], BuildRequest(Scope.CHANGED, (path,))).tasks == expected
```

The example is an existing case, not an extra test. First docstring line names requirement; the CI record_case fixture derives the JUnit link from it. Do not supply the same ID twice. Existing scenario IDs remain stable.
- Existing expectations change only when the CR permits a contract change. Run new node, reproduce bug before fix where possible, then file and required full verification. Check actual JUnit result.
