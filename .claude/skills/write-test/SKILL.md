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
- Test software behavior, not agent instructions, required comments, folder conventions or a hardcoded list of repository files. A parser test uses controlled input; a workflow configuration test checks required runtime behavior or a safety rule.
- Prefer exercising the public operation with external services simulated over mocking the operation itself to check argument forwarding. Reuse an existing test when it detects the same fault.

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
- Declare the tested source file in the test module's YAML header using `tests` (a repository-relative path or list of paths). See the header API linked in documentation-spec.md. The test module purpose is a YAML-only description; individual tests document their behavioral contracts.
- For a requirement test, the first docstring line starts with its requirement ID (`interval-02`, `sys01-01`), or comma-separated IDs when the assertions directly exercise more than one. Use `@verifies.<id>` immediately before a Behave scenario for its declared requirements. Link only behavior the test actually checks. Alternatively declare `verifies` in module metadata for a module-level requirement test. A unit test of a software item may instead use a plain description; do not invent a requirement solely for traceability.
- Add a short comment block above the imports explaining what the test file exercises, how it does so and which external dependencies are simulated.
- Give every test function a short docstring describing its observable contract. The navigation index extracts the first line and explicitly declared requirement ID; missing links remain visible and must not be invented.
- One behavior per test.
- Actual collected cases and outcomes remain in JUnit, separate from the source index.
- Same behavior with different inputs: use `@pytest.mark.parametrize`.
- Errors: `with pytest.raises(<ExactError>):`.

## Change an existing test
Only when the contract changed and the change request lists the test under "may change". Otherwise the test is right and the code is wrong.

## Check
1. Run the new test: `pytest tests/unit/test_<module>.py::<test_name> -q`.
2. For a bug fix: the test must fail before the fix and pass after it.
3. Run the whole test file.
