---
kind: change_request
component: verification
purpose: Distinguish isolated package tests from integration tests of public CI commands.
id: CR-123
title: Unit and command integration tests
status: done
requirements: [sys02-01, sys02-02, sys02-04, sys02-05, sys02-06, sys02-07]
---

# CR 123 — Unit and command integration tests

## Plan

- Separate pytest unit tests by production package and integration tests by scenario. Keep shared fixtures separate, move existing tests without changing their expected behavior, and split pure parsing, merge/cleanup policy, job definition and workflow marker tests from mixed files.
- Exercise the real public CLI and application with a reusable mock CI environment. The fixture creates a real local checkout and bare Git remote. Register exact gh command responses, refuse unregistered external processes, allow only local Git transport and simulate Woodpecker results with real output files. Do not mock the application or command handler in these command-level tests.
- Verify PR, DEV and MAIN dispatch, custom/explicit selection, merge checks and apply (including stale evidence), cleanup preview/apply, unauthorized request, timing, recovery and independent publication dispatch, release preparation, staging, context generation, partitioning and report display. No live GitHub writes, builds, package releases or Pages deployments.
- Preserve the existing ci/features Gherkin suite and its selector root, the standard CI workflow choices and full-suite selection. Update current operating instructions, skill and source-test selection paths. Historical CR records remain unchanged.
- Verify full pytest and Behave, Ruff, context and stored output. Check that the existing test cases are retained apart from deliberate new command cases. No production code, dependency or workflow changes.

## Report

- First full candidate run failed during pytest collection because `request` is a reserved pytest fixture name; Ruff also identified four files requiring formatting. Corrected both in `1f62dadc`.
- [Second run](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52121525608): 636 pytest cases passed, one failed; all 11 Behave scenarios, Ruff and context passed. The cleanup fixture ran `git push` outside a checkout, unlike the hosted command workflow. Corrected the working directory in `634dc93f` without changing production code.
- [Focused command run](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52121919041): 13/13 passed on `634dc93f`.
- Consolidate the overlapping Behave merge and job dispatch scenarios into the public CLI integration tests; keep the two direct job scenarios and the two PR refusal scenarios in Behave. Preserve explicit PR test selection and requirement links. Simulate a squash merge with actual local Git commits and assert the resulting DEV ref and content. [Consolidation run](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52122305031): 639 pytest cases and four Behave scenarios passed; context passed; Ruff required formatting in two files.
- Move 11 isolated command handler and application routing test functions to `unit/commands/test_dispatcher.py` and `unit/application/test_remote_application.py`. Share common example event data. Extract `MockCI` into `ci/tests/support/mock_ci.py` so pytest and Behave use the same GitHub and Woodpecker simulation. [Shared fixture run](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52122698044): all 639 pytest cases passed; three of four Behave scenarios passed. The renamed fixture workflow was not updated in the matching Then step; corrected that scenario and Ruff formatting. Add real command-level targeted cleanup (current, stale and protected ref) and explicit release draft scenarios to cover the existing public commands. [Full run](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52123014131): 643 pytest cases and four Behave scenarios passed; context passed. Ruff identified three remaining formatting changes, corrected without changing test assertions. [Final candidate run](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52123231138): 360 unit cases, 283 pytest integration cases and four Behave scenarios passed; Ruff and context passed. Candidate `9674bd60` and DEV squash commit `ff8b8c8e` have identical trees. [PR #157](https://github.com/brainboxemb/exp.2026-019.cbpf-build/pull/157) merged; [DEV context](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52123519084) published for the integrated revision.
