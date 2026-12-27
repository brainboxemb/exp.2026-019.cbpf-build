---
kind: change_request
component: run-history
purpose: Check local and downloaded build reports through one method.
id: CR-114
title: Shared attempt evidence
status: done
requirements: [hosted-publication-04, hosted-publication-05]
---

# CR 114 — Shared attempt evidence

## Plan

- AttemptEvidence holds the report download, checked record and validation error. Use one read() method for local output and downloaded report evidence. Remove the old tuple return and the duplicated local try/except in BuildAttempt.read(). Keep the existing native outcome and missing/invalid evidence behavior.
- Reuse the report downloaded to resolve source identity. Never download when reading local output. Keep original manifest and build_record validation, old report formats and saved record.json unchanged.
- Review test_run_record.py and hosted storage tests. Migrate direct evidence calls to the object and run each existing outcome validation case for local and already downloaded reports. Require no additional downloads in either case. Preserve all prior assertions.
- Verify lint, pytest, Behave, context and exact candidate evidence.

## Report

- [Final PR run 52077834400](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52077834400) passed 658 tests, Ruff, context and build/output checks after one formatting correction. [PR #143](https://github.com/brainboxemb/exp.2026-019.cbpf-build/pull/143) merged DEV `16b00f30`. [Integrated DEV run 52078016997](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52078016997) verified the same 658 tests and activated commands `9a578956`.
