---
name: operate-ci
description: Run, inspect or merge a CI job in EXP-019. Use when asked to test a change, run CI, refresh context, check a build result, merge a PR or measure a CI run. Do not use for implementing changes to the CI tool itself.
---

# Operate CI

1. Read the actual diff and select work that can detect the affected failures. A documentation-only change needs context if it changes indexed content, not a full software build. A Python behavior change needs affected tests and lint; cross-module changes need the standard source suite.
2. Submit one command at a time in permanent issue #63. Bind verification to the requested source SHA. Do independent work in the authorized scope while CI runs; do not start a second job for the same target before checking its current result.
3. Follow the command reply to its run. Read record.json on the matching build/pr-N or build/dev. Confirm exact source SHA, run ID and attempt, selected workflows, conclusion, build and output evidence. Read JUnit for concrete test outcomes when needed. A successful dispatch, skipped job or unrelated run is not verification.
4. On failure, read the failing report or relevant log. Reproduce or identify the cause, correct it and rerun affected work. Never weaken a test or broaden permissions to obtain a passing run.
5. For an authorized merge, verify the current candidate before /ci merge PR. Confirm the merge actually completed and inspect the resulting DEV revision. If its tree differs from the verified candidate, select verification covering the difference. State exactly what was tested. Integrated DEV work and command activation are explicit; MAIN promotion is separate.

## Select work

| Need | Command |
| --- | --- |
| Standard PR verification | `/ci job pr PR` |
| One relevant pytest file or case | `/ci job pr PR ci-pytest PYTEST_SELECTION=PATH[::TEST]` |
| Python lint and format only | `/ci job pr PR ci-lint` |
| Behave only | `/ci job pr PR ci-behave` |
| Refresh DEV navigation | `/ci job dev context` |
| Standard DEV verification | `/ci job dev` |

- Replace PR and PATH with real values. Use the existing explicit SHA form when the caller supplied a specific SHA. Standard PR/DEV jobs select lint, pytest and Behave, not HTML or packages.
- Select context for indexed source changes, docs for required HTML verification, and packages for required packaging. Do not select the full MAIN job as a development test.
- Do not edit job files for one-off selection or add tooling around an existing command.
- For timing, use `/ci timing RUN ATTEMPT`. For release, cleanup, publication and custom jobs, read the corresponding section of ci/docs/operations.md. Verify the exact reviewed SHA before command activation; never execute fork code or bypass authorization.

## Read outputs

Read record.json first. It describes the latest job only. Read output/<workflow>/record.json for the individual workflow's revision, attempt, outcome and parameters. Do not combine independent runs as proof of one successful job. Read logs/build/ for recent logs and doc/<target> for the navigation index. See the [storage layout](../../../ci/docs/architecture/publication.md#storage).
