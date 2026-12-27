---
kind: change_request
component: verification
purpose: Distinguish isolated package tests from integration tests of public CI commands.
id: CR-123
title: Unit and command integration tests
status: in-progress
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

- Verification pending.
