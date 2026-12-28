---
name: write-test
description: Add, audit, consolidate or improve software tests and reproduce defects. Use for test behavior and fault detection; use write-code-documentation for explanatory docstrings alone and operate-ci to run existing tests.
---

# Write test

Use the owning product's paths and commands in CLAUDE.md. CI unit tests live under `ci/tests/unit/<package>/`; integration tests under `ci/tests/integration/<topic>/`. Shared fixtures are in `ci/tests/conftest.py`. Keep public command scenarios in `ci/tests/integration/commands/test_<topic>_command.py`. Put tests that replace internal application operations under `unit/`. For a public command integration test use the `mock_ci` fixture in `ci/tests/integration/conftest.py`. It uses the same `ci/tests/support/mock_ci.py` environment as Behave: simulate external GitHub and Woodpecker calls, but run the real CLI, application and local Git. The environment uses `mock_github.py` for external GitHub responses and `mock_woodpecker.py` for native workflow results. Use the existing `hosted_runs.py` helpers for saved run records and controller requests. Keep related storage, recovery, context and Pages integration scenarios in separate files. For snapshot-only Git tests use the empty `remote` fixture in `ci/tests/integration/storage/conftest.py`; there is no need to construct the hosted CI simulator. Gherkin scenarios for direct job execution and refused PR requests are in `ci/features/`. Do not repeat the same public command scenario in both frameworks. The consumer uses its existing tests/ layout.

## Choose a useful test

- Identify the concrete fault the test would catch and the expected observable behavior. Read existing cases before adding one. Prefer tests of the public interface or operation, with actual output and failure assertions.
- Cover normal behavior, meaningful boundaries and failure paths. Parameterize distinct inputs that exercise the same rule; do not repeat equivalent cases just to increase the count.
- For a regression, reproduce the failure on the old code when feasible, then prove the fix passes. If it cannot be reproduced, state the limitation.
- Simulate external GitHub calls, time or process results where needed. Use real temporary files and local Git repositories for file/ref behavior. Do not mock the operation being tested merely to inspect argument forwarding. Check external requests when they are the observable result or safety boundary.
- Do not test agent instructions, comment presence, arbitrary filenames or internal object identity as software behavior. Configuration tests are useful only when they check required runtime behavior or safety.
- Improve or remove redundant, brittle or incorrect tests when there is a concrete reason and equivalent valid behavior remains covered. Never change expectations just to make a failing build green.

## Write and document

Follow write-code-documentation and the coding standard's test scenario format. Describe the starting conditions, action, expected result and simulated dependencies. One sentence or a requirement ID is not a scenario.

- Keep each test focused on one behavior; check all observable results needed to establish that behavior.
- Use descriptive names, reusable fixtures and pytest.mark.parametrize. Use pytest.raises with the specific exception. Assert actual output, errors and absence of forbidden effects; avoid incidental internal call order or exact wording unless required.
- Link only requirements or use cases actually exercised. Preserve an existing ID prefix on the first docstring line; use @verifies.<id> for Behave. File-level tests metadata identifies the software target. See documentation-spec.md section 5.
- Test collection and results come from native JUnit, not the static source index. The CI pytest collection hook writes the authored requirement IDs as a `verifies` property for each executed case using the same prefix rule as context generation. Do not duplicate the IDs in a separate fixture or infer them from test names.

## Verify

Run the selected test using CLAUDE.md (CI: `python -m pytest -c ci/pyproject.toml ci/tests/<path>.py::<test_name> -q`), then its file and affected suite. Use operate-ci for hosted runs. For regression tests, check that the old implementation fails for the intended reason, not an unrelated setup error. For other tests, review whether the assertions would detect the specified fault. Review the diff and report which cases ran; passing tests alone do not measure fault-detection effectiveness.
