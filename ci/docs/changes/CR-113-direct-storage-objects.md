---
kind: change_request
component: hosted-publication
purpose: Call the storage and Pages objects directly from their CLI and command handlers.
id: CR-113
title: Direct storage and Pages calls
status: done
requirements: [commands-04, hosted-publication-01, hosted-publication-02, hosted-publication-03, hosted-publication-06]
---

# CR 113 — Direct storage and Pages calls

## Plan

- Remove the internal store_run, publish_run and process_run wrappers. After checking the native event, the hosted CLI creates BuildStorage or PagesPublication directly. The remote recovery command creates BuildStorage with StorageMode.RECOVERY.
- Keep the existing CLI arguments, trusted event checks, saved report, storage mode constraints and independent publication behavior. No workflow changes.
- Review test_hosted_publication.py and test_remote.py. Move calls to the existing objects and preserve actual storage, recovery, branch isolation and report assertions. Verify lint, pytest, Behave, context and exact candidate evidence.

## Report

- [Final run 52077396449](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52077396449) passed 652 tests, Ruff, context and build/output checks. [PR #142](https://github.com/brainboxemb/exp.2026-019.cbpf-build/pull/142) merged DEV `d34c9537`. Initial run needed one formatting correction. All real Git recovery and Pages isolation assertions retained.
