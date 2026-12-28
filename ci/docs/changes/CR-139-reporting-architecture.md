---
kind: change_request
component: summary
purpose: Document current native report processing and the test environment responsibilities.
id: CR-139
title: Reporting architecture documentation
status: done
requirements: [summary-01, summary-06, job-05, context-05]
---

# CR 139 — Reporting architecture documentation

## Changes

- Separate local development, native report parsing and workflow outcome descriptions into readable current-design sections.
- Identify the actual parser and shared validators, the existing combined CI pytest XML filename, and the difference between unavailable counts and an observed aggregate exit.
- Close CR-138 with its verified result. No executable statements, test assertions, requirements, dependencies or workflows changed.

## Report

- Baseline DEV `da9aec8c` has the exact tree of [final CR-138 run 52303760136](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52303760136), all 689 cases passed. The documentation candidate is verified with lint and context; its exact run and merged revision are recorded in the PR.
