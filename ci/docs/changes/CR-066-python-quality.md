---
kind: change_request
component: ci-lint
purpose: "Adopt reproducible Python lint and format checks."
id: CR-066
title: Python quality checks
status: in-progress
requirements: []
---

# CR 066 — Python quality checks

## Plan

- Define a concise Python coding standard referencing PEP 8, PEP 257 and Google-style docstrings. Pin Ruff as a development tool and configure Python 3.12, width 100, E/F/I/UP/B/SIM (except E501).
- Provide a separate native ci-lint workflow that checks lint and formatting without modifying source.
- Measure the existing violations before fixing them. Review safe fixes and manual corrections, preserve behavior and metadata. No blanket suppressions or unsafe fixes.
- After the baseline is clean, enable ci-lint in standard PR, DEV and MAIN jobs; keep custom selection unchanged. Verify full tests, documentation and lint. No static type-checker or new runtime dependency.

## Progress

- Baseline DEV 4ef32bec7f632817d12b3e67e3c5fa366e3520e1: [51435324941](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51435324941) passed 387 tests and scenarios. No configured linter or formatter before this change.

## Report

Pending verification.
