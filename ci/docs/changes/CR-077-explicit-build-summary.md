---
kind: change_request
component: summary
purpose: Publish the retained build report explicitly in GitHub Actions.
id: CR-077
title: Explicit build summary
status: in-progress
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

- Verification pending.
