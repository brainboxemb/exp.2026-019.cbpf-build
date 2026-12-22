---
kind: change_request
component: publication
purpose: "Activate independent run-attempt storage and recover missed completion events."
id: CR-052
title: Independent run record storage
status: in-progress
requirements: [sys-02, sys-21, hosted-publication-01, hosted-publication-02, hosted-publication-03, hosted-publication-04, commands-04]
---

# CR 052 — Independent run record storage

## Plan

- Intended behavior: keep one compact record on each `runs/<run-id>-<attempt>` branch. Store successful, failed and cancelled attempts independently of product publication. Recover missing recent attempts with scheduled or owner-requested reconciliation, and recover one exact attempt on demand. No build is repeated.
- Stays the same: read-only CI, 30-day artifact retention and explicit verified run-branch cleanup, fixed trusted code for writes, separate build/context/website storage, legacy run branch untouched. Do not retain raw logs or parameters in Git.
- Levels touched: use cases, system/module requirements, architecture, API, workflow, implementation, tests.
- Affected code: run_history, run_record, snapshot, snapshot_content, hosted_publication, commands/request and dispatcher, existing publication listener.
- Tests: review and execute existing run-record, hosted-publication, snapshot, cleanup and remote command regressions. Add recovery/retention/retry, invalid evidence and idempotence coverage.
- Verification: full source job via the committed job.yml. Activate the tested maintenance revision by guarded fast-forward; activate only the stable publication listener on MAIN (no full product promotion). Record real completed attempts, including a failed attempt, and verify one-file parentless branches and independent legacy storage. Verify automatic reconciliation separately.

## Progress

- Baseline DEV `b9ec9c579c58c7c58d2b897284b618a678e1b02a`. CR-042 implemented per-attempt storage locally but the active MAIN publisher still writes the shared run branch. Recent explicit CI runs exist without publication events; the precise platform trigger cause is not established.
- The previous CI result is [51152210324](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51152210324): 279 pytest tests and 4 Behave scenarios passed.

- Implemented native record identity, shared report validation, one-ref recovery, idempotent writes and verified-evidence preservation. Scheduled recovery uses a separate lock from product publication; the run ref lease handles collisions. Added focused regression tests and workflow contract tests.

## Report

Pending verification.
