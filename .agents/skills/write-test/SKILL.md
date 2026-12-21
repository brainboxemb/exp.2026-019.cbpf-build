---
name: write-test
description: Add or revise a behavioral pytest test in EXP-019. Use for regression cases or new behavior, including declared requirement references.
metadata:
  author: brainboxemb
  version: "0.1.0"
  source: brainboxemb/exp.2026-019.cbpf-build
  adapted_from: brainboxemb/exp.2026-020.python-project
---

# write-test

Provisional: not yet evaluated on independent agent runs.

- Read the requirement and existing assertions before selecting expected results. Extend the existing parameterized case when intent is unchanged. Add a distinct case only for a different fault or boundary.
- Tooling tests live in `ci/tests/<responsibility>/test_<module>.py`; root library tests live in `tests/`. For named targets use `ci/tests/planning/test_targets.py`.
- For a requirement-linked CI test, use `record_case` from `ci/tests/conftest.py`. Give the test an intent docstring and unique stable CASE_ ID. Parameterized invocations share the case ID and retain separate JUnit outcomes. Example of an existing intent:

```python
def test_invalid_config(old, new, record_case):
    """Reject malformed or policy-weakening target definitions."""
    record_case("CASE_TARGET_INVALID_CONFIG", "REQ_TARGET_CONFIGURATION")
    with pytest.raises(ValueError):
        load(CONFIG.replace(old, new, 1))
```

- New test modules use this header, adapted to their actual subject:

```yaml
---
kind: unit_tests
component: build-selection
subject: ci/ci_tools/planning/targets.py
purpose: Detect incorrect named target selection.
context:
  requirements: ci/docs/requirements.md
  design: ci/docs/architecture.md#des_target_selection
  verification: ci/docs/verification.md#test-specification
---
```

Place the header in the module docstring below its summary. Add the module and scenario to `ci/docs/verification.md`. No separate test catalog.
- Focused check: `python -m pytest -c ci/pyproject.toml ci/tests/planning/test_targets.py -q --tb=short`. Append a test node to isolate it. Use AGENTS.md for full CI and actual JUnit evidence. A declared link does not prove execution.
