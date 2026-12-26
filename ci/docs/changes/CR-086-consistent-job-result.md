---
kind: change_request
component: job
purpose: Keep job status consistent with retained workflow evidence and the actual process exit.
id: CR-086
title: Consistent job failure reporting
status: done
requirements: [job-02, sys05-01, sys05-04]
---

# CR 086 — Consistent job failure reporting

## Plan

- Quality plan #104 (Q12). In DEV 13fda671, execute_job returns failure on malformed workflow evidence but leaves passed=true when Woodpecker returned zero. A contradictory nonzero or unfinished marker can also be reported as a successful job until storage rejects it.
- Report failure at the owning job adapter for invalid or contradictory observed workflow evidence. Preserve the observed Woodpecker exit code, diagnostics, manifest and existing storage rejection. Missing markers remain unobserved; do not introduce a new completeness or merge gate.
- Add regression cases for malformed, failed and unfinished observed markers following a zero native exit. Verify the return code, retained job, Markdown, manifest and compact evidence rejection. Keep existing native-success, failure and absent-marker tests.
- Run the standard PR verification plus context; record exact evidence on the PR. No new dependencies, features or MAIN promotion.

## Report

- [Run 51951729566](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51951729566), source `51b2b85f`: all 554 native cases, Ruff, context and build/output evidence passed. [PR #112](https://github.com/brainboxemb/exp.2026-019.cbpf-build/pull/112) merged DEV `5ff403f5`. Three new cases reproduce invalid and contradictory observed workflow markers; native exit code and failed job result are retained separately.
