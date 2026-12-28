---
kind: change_request
component: verification
purpose: Organize snapshot scenarios by stored content and share local Git setup.
id: CR-128
title: Snapshot test organization
status: in-progress
requirements: [sys02-04, sys02-06]
---

# CR 128 — Snapshot test organization

## Plan

- Split snapshot content tests into build files and logs, per-workflow output, context inventories and Pages snapshots. Preserve all test assertions, parameters and requirement links.
- Share the empty local bare repository fixture and Git command helper across snapshot tests. Do not initialize a full hosted simulator for these tests.
- Keep existing source-ref protection and concurrent update cases in test_snapshot.py. Update current test instructions and close CR-127.
- No changes to production code, requirements, dependencies or workflows. Qualify lint, pytest, Behave and context and compare JUnit inventories against the previous candidate.

## Report

- Baseline DEV `09da722c`: [run 52132467926](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52132467926), 648 pytest and four Behave cases passed.
- Verification pending.
