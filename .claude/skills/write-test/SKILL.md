---
name: write-test
description: Add or change a behavioral test for a new contract, boundary or regression. Do not use for only running tests.
metadata:
  author: brainboxemb
  version: "0.2.0"
  source: brainboxemb/exp.2026-020.python-project
  adapted_from: brainboxemb/exp.2026-020.python-project
---

# Write test

Provisional: not yet evaluated on real agent runs.

- Use the existing owning module under ci/tests/<responsibility>/ for tooling, or tests/ for the example library. Check conftest.py for fixtures first.
- Add a case only when an existing test would not detect the new fault, boundary or behavior. Test observable contracts; internal call-count assertions are justified only for explicit I/O or performance contracts. Parameterize equal intents.
- Read the requirement and actual behavior. Use pytest.raises for contract errors. Where the existing record_case fixture applies, record one stable CASE_ ID and existing REQ_ ID per intent; do not invent requirement IDs.

```python
def test_context_target_without_tasks(record_case):
    """Detect accidental selection of software or HTML tasks."""
    record_case("CASE_TARGET_TASK_SET", "REQ_TARGET_SELECTION")
    # Use the existing test fixture and selection contract.
```

The example shows the existing case identity, not a new test to add. Use actual assertions and existing fixtures.
- New module: add its purpose and scenario to docs/verification.md, and a module docstring with the actual subject, context paths and scope. No duplicate test inventory.
- Change expectations only for an intentional contract change listed in the CR.
- Run the new node, reproduce the bug before fixing where possible, run the file and full documented CI. Preserve raw JUnit evidence; do not claim queued or skipped checks as passed.
