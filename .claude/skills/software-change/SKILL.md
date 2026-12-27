---
name: software-change
description: Implement a behavior change, defect fix or refactoring and verify its observable result. Use for executable code changes. For test-only changes use write-test; for source comments and docstrings use write-code-documentation.
---

# Software change

Use the owning product paths and branch policy in CLAUDE.md. Use operate-ci for hosted checks.

## 1. Understand and plan

1. Read the request, relevant use case/requirement, actual code and tests. Identify the expected behavior and the failing or missing behavior. Find callers, exports, configuration and indirect uses of the changed interface. Do not assume a diagram or green test suite proves the code is correct.
2. Prefer an existing standard-library or project component over a custom parser, dispatcher, validator or file handler. Check the dependency cost and fit before adding a library. Use cohesive classes for stateful operations, composition and explicit dependencies; keep simple calculations as functions. Keep CLI parsing, application orchestration, business decisions and I/O in their respective layers.
3. For behavior, public API or architecture changes, copy .claude/skills/software-change/assets/change-request.md to the next unused CR in the owning product's docs/changes/. Record scope, unchanged contracts, affected callers, tests to review/run/change and actual verification commands. Small corrections without contract changes need only a clear commit/PR explanation.
4. For a bug, reproduce the incorrect observable behavior with an existing or focused test before fixing it when feasible. Record why a reproduction is unavailable rather than claiming it ran. Use write-architecture for changes crossing module boundaries.
5. Update the requirements or design only where the intended contract changes. Do not rewrite requirements to justify an existing bug or add a CR solely to satisfy a process. Do not seek approval again for work already authorized.

## 2. Implement

- Choose the solution that best meets the intended behavior, architecture and long-term maintainability. Fix the underlying cause, not just the visible symptom. Do not minimize the diff at the expense of code quality.
- Refactor or replace affected components when necessary for a sound design. Remove superseded code, duplicated logic and temporary workarounds. Keep public interfaces stable unless the authorized change requires otherwise. Keep unrelated changes outside the scope.
- Validate external inputs at their boundary. Preserve authorization, exact revision checks and side-effect guards. Keep errors observable; do not catch and silently discard unexpected exceptions.
- Use write-test for behavior and regression tests and write-code-documentation for explanatory comments and docstrings. Review test quality as well as count; keep useful assertions. If a test is wrong, redundant or implementation-bound, document the reason and preserve the behavior it was meant to check.
- Review the diff for unused code, duplicated decisions, accidental coupling, inconsistent error handling and unclear explanations. Use the configured Ruff commands; never hide errors with blanket suppressions.

## 3. Verify and deliver

1. Run the affected tests first, then the required source suite for cross-module changes. Use commands in CLAUDE.md/operate-ci. Do not run unrelated package or HTML work.
2. Resolve failures at their cause. A test failure is not permission to change expected behavior. Verify both success and relevant refusal/error paths.
3. Record the exact candidate SHA, executed commands, run links, outcomes, changed tests and open risks in the PR. Merge only the verified candidate through the approved route. Check the resulting target; do not infer completion from a dispatch.
4. Keep CR Plan intact and record meaningful deviations in Progress. Close the CR with verified results in the next independently planned change or a documentation-only PR, not by rebuilding unrelated software.
5. Continue authorized work while waiting for CI where possible. Report genuine blockers and remaining verification; never promise background work.
