---
name: write-test
description: Add or change a test in this Python project. Use when asked to add a test, cover a bug or boundary case, or change an existing test. Do not use for only running the test suite.
---

# Write test

Test commands are in `AGENTS.md`. Paths and requirement ids: `docs/documentation-spec.md` sections 2, 3 and 5.

## Where
- Module behavior (module requirement): `tests/unit/test_<module>.py`. Create the file if it is missing.
- System behavior seen from outside (system requirement): `tests/integration/test_<topic>.py`.
- Shared fixtures live in `tests/conftest.py`. Check there first. Do not duplicate a fixture.

## When to add a test
Add a test only if it covers one of these and no existing test would already fail when the behavior breaks:
- new behavior
- a boundary: empty input, one item, the limit, invalid input
- a bug you reproduced (regression)

Do not add a test to raise the test count. Do not assert internals: private functions, call counts, or exact error text that is not part of the contract.

## Template
```python
def test_<function>_<situation>_<expected>():
    """interval-02: <one sentence: what must hold>."""
    # arrange
    ...
    # act
    result = ...
    # assert
    assert result == expected
```
- The first docstring line starts with the requirement id (`interval-02`, `sys-01`). No requirement yet: add it first (skill `write-requirements`).
- One behavior per test.
- Same behavior with different inputs: use `@pytest.mark.parametrize`.
- Errors: `with pytest.raises(<ExactError>):`.

## Change an existing test
Only when the contract changed and the change request lists the test under "may change". Otherwise the test is right and the code is wrong.

## Check
1. Run the new test: `pytest tests/unit/test_<module>.py::<test_name> -q`.
2. For a bug fix: the test must fail before the fix and pass after it.
3. Run the whole test file.
