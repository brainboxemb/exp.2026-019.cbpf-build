---
kind: change_request
component: verification
purpose: Verify recovery refusal and publication isolation against real Git refs.
id: CR-076
title: Storage acceptance checks
status: in-progress
requirements: [sys06-06, sys06-07, sys06-08, sys06-09, sys06-19, sys07-04, sys07-05, sys07-06]
---

# CR 076 — Storage acceptance checks

## Plan

- Preserve all existing regressions and use the real local Git snapshot writer.
- Verify that closed, changed and cross-repository PRs cannot be restored, including a source change after the initial check.
- Verify that recovery of integrated output refuses a changed source commit.
- Verify that a multi-workflow recovery with one newer destination is rejected atomically.
- Verify that successful and refused recovery leave existing navigation and Pages refs unchanged.
- Compare complete Git ref identities before and after refused operations.
- Run the publication tests first, then the standard source verification and context. No HTML, package builds or real remote mutations outside the ordinary CI job.

## Report

- Verification pending.
