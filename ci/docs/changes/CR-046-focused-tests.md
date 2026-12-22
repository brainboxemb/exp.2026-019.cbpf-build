---
kind: change_request
component: ci
purpose: "Run only the CI tool tests needed for the current development change."
id: CR-046
title: Focused CI tool tests
status: in-progress
requirements: [sys-05, sys-12, sys-14, cli-02, project-02]
---

# CR 046 — Focused CI tool tests

## Plan

- Intended behavior: Discover and execute individual tests or selected files locally using native pytest and Behave. Allow the same selection in a recorded `ci-test` run and in an explicit GitHub workflow dispatch at the requested revision. No unrelated test suites or packaging.
- Stays the same: Full ci-test runs, PR/push checks, promotion, task identities, artifact/report formats, existing test expectations and the native test frameworks.
- Levels touched: Use cases, system and module requirements, execution architecture, API, CLI and GitHub workflow.
- Affected code: `ci/ci_tools/cli.py` (selection and evidence), `ci/ci_tools/adapters/project.py` (native argument vector), `.github/workflows/ci.yml` (optional dispatch input). Reuse executor and reporter.
- Tests:
  - Review: `ci/tests/execution/test_cli.py`, target selection and executor tests.
  - Execute: focused CLI/selector tests, full CI pytest/Behave, required PR verification.
  - May change: add focused selector tests and a real native subprocess fixture; keep existing test expectations.
- Verification: Run a selected pytest node and Behave scenario; check exact selected test results and no unrelated task/artifact. Verify rejection of invalid paths and incompatible targets. On GitHub dispatch CI with target ci-test, test_selection and expected_revision, benchmark disabled. Compare the observed revision and test counts to the request.

## Progress

- Baseline DEV `d818352546836f62de2bef4205c57c1c673d58b2`: [51053143593](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51053143593) passed.
- Design proposed before implementation in `b6e0bdec6c4e4e36b1be6aa57ab598c5c410b113`.
- Added native selection and the existing workflow's optional dispatch input. Regression tests exercise actual pytest and Behave subprocesses with a deliberately failing unselected neighbor.

## Report

Implemented; candidate CI and exact hosted dispatch verification pending. No local execution claimed.
