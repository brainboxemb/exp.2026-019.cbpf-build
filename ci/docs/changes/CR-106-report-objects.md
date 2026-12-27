---
kind: change_request
component: summary
purpose: Render saved job and command results through separate report objects.
id: CR-106
title: Job, command and run reports
status: in-progress
requirements: [summary-01, summary-02, summary-03, summary-04]
---

# CR 106 — Job, command and run reports

## Plan

- JobReport renders one job result; CommandReport reads the original command text and renders the operation result. RunReport reads one output directory and writes the native summary. Remove the internal job_summary and command_summary functions and use the same job renderer during execution and saved-report generation.
- Preserve the existing report() entry point, CLI, Markdown headings, escaping, missing evidence behavior and output files. No YAML dependency in the command listener. Keep small stateless helpers for formatting and counting tests.
- Review test_summary.py, build trigger and execution tests. Preserve every existing assertion. Add independent job and command report test. Update class diagram and verify full source tests, Ruff, context and exact candidate evidence.

## Report

- Verification pending.
