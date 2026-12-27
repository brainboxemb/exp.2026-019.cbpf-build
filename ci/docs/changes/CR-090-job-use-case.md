---
kind: change_request
component: job
purpose: Verify the selected PR job modes through the owner command and native execution adapter.
id: CR-090
title: PR job use-case verification
status: done
requirements: [commands-05, commands-06, job-01, job-03, job-04, sys04-01, sys04-03]
---

# CR 090 — PR job use-case verification

## Plan

- Quality plan #104 (Q10/Q12). Use case uc03-01 describes standard, custom and direct workflow requests and rejects stale or closed PRs. Existing Behave covers the standard DEV path; extend the same fixture to execute all three PR modes through the real owner command and job adapter, with a specific test selector in direct mode.
- Check dispatched PR identity, reviewed controller, exact revision, mode and parameters. Verify only the selected workflow runs and the report and manifest retain its result. Refuse a closed PR and a changed reviewed head before dispatch.
- Link the observed scenarios directly to uc03-01. Simulate GitHub and Woodpecker boundaries and the hosted controller handoff; do not claim a live hosted end-to-end test. Retain all existing source and controller configuration regressions.
- No production code, policy or schema change. Run Ruff, pytest, Behave and context.

## Report

- [Final run 51954846708](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51954846708), source `1651b7cc`: 571 native cases, Ruff, context and build/output evidence passed. [PR #116](https://github.com/brainboxemb/exp.2026-019.cbpf-build/pull/116) merged DEV `6ed7df33`. The first run passed the tests and required one formatting correction. [Integrated DEV run 51955100189](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51955100189) succeeded.
