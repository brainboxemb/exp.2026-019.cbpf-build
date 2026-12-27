---
kind: change_request
component: verification
purpose: Use real local Git for job and cleanup integration tests and isolate package checks.
id: CR-125
title: Real Git component tests
status: done
requirements: [sys01-03, sys02-04, sys02-06, sys03-02, sys03-04, sys03-07, sys03-08, job-02, cleanup-04]
---

# CR 125 — Real Git component tests

## Plan

- Run the existing job adapter tests in committed local Git repositories from the shared environment. Remove mocked rev-parse and status results; preserve controlled native runner responses and marker-file failure cases. Keep the lightweight filesystem fixture for job definition unit tests.
- Run local targeted cleanup, stale-preview refusal, the actual lease check and partial deletion outcomes using real local refs. Simulate a branch advancing after inventory but before deletion. Keep all refusal and error assertions.
- Move cleanup inventory and merge package-only cases to unit directories. Retain the local CLI merge refusal test using the real application and shared GitHub boundary.
- Keep production code, requirements, dependencies and workflow choices unchanged. Preserve all existing test cases and test selection paths for the job adapter.
- Verify ci-lint, ci-pytest, ci-behave and context on the exact candidate. Check merged DEV and its navigation index.

## Report

- Baseline: DEV `69f6412b`, candidate `767fe1b2`, [run 52126340363](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52126340363): 648 pytest and four Behave cases passed.
- [Initial run 52128895154](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52128895154) failed to collect tests: a context-manager edit damaged the closing parenthesis in a fixture loop. Rebuilt the edits from the verified baseline using exact context-manager replacements. Behave passed; pytest, Ruff and context require re-verification.
- [Run 52129126162](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52129126162): 647 pytest cases passed, one failed; all four Behave scenarios and context passed. The directory-selection test still expected one case in the merge unit directory, which now contains 34. Check the exact selected test file set instead of a fixed directory count; keep the exact case count for individual file/test selectors. Applied the remaining Ruff blank-line correction.
- [Final candidate run 52129359607](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52129359607): 419 unit, 229 pytest integration and four Behave cases passed; Ruff and context passed. Candidate `034c0a3d` and DEV squash `d87dedde` have identical trees. [PR #159](https://github.com/brainboxemb/exp.2026-019.cbpf-build/pull/159) merged; [DEV context](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52129554643) published.
