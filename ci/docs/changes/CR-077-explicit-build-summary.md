---
kind: change_request
component: summary
purpose: Publish the retained build report explicitly in GitHub Actions.
id: CR-077
title: Explicit build summary
status: done
requirements: [sys05-14, summary-03]
---

# CR 077 — Explicit build summary

## Plan

- Run 51813996970 completed successfully and retained reports/summary.md with 495 passing tests, but the owner could not see the build report on the Actions Summary page. The API does not expose the rendered summary, so the exact display failure is unconfirmed.
- Separate generation from publication. Keep the existing Markdown and manifest produced by the source job. Publish that exact file from an always-run controller step; when unavailable, show the actual run, attempt and execution status without creating false build evidence.
- Disable the implicit summary environment for the source invocation, including older source revisions, to prevent duplicate reports.
- Review execution and summary tests. Verify the actual publication shell with successful, failed and absent reports, the step ordering and unchanged source report. Verify the source job still retains its report for both exit outcomes. Run standard source verification and context; no HTML or packages.
- Activate the verified controller separately on commands after merging to DEV, and inspect the actual publication step in a DEV run. Do not promote MAIN.

## Report

- [51828168545](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51828168545): 62 targeted execution tests passed; Ruff and context passed.
- [51828335128](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51828335128), source `b99bd45b`: 497 pytest cases and four Behave scenarios passed, with Ruff, context and verified build/output evidence. The six new shell cases exercise the actual workflow commands for success, failure and skipped execution, with and without a retained report. Existing job tests verify the retained report hash and absence of an implicit Actions summary write for both exit outcomes.
- The controller change requires separate activation on commands. The verified source tests do not themselves prove the rendered GitHub web UI; inspect the explicit publication step on the subsequent DEV run. No HTML or package build.
