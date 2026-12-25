---
kind: change_request
component: verification
purpose: Verify recovery refusal and publication isolation against real Git refs.
id: CR-076
title: Storage acceptance checks
status: done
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

- [51812769393](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51812769393): 154 publication tests passed; four new cases failed during test setup because the seeded PR documentation snapshot lacked repository ownership metadata. Corrected the fixture without changing production code.
- [51812963428](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51812963428): all 158 publication tests passed, including the new refusal cases. Applied the exact Ruff formatting correction from this run. Full source verification remains required.

- [51813614662](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51813614662), source `2878ef5b`: 491 pytest cases and four Behave scenarios passed. Ruff, context and exact attempt evidence were verified. All 158 publication tests passed as part of this suite.
- The new cases use real local Git refs and mocked native GitHub data. They establish refusal for the tested closed, changed and fork PRs, final source recheck, changed integrated source, atomic multi-workflow refusal and unchanged navigation/Pages refs. No production code was changed. This does not establish all system acceptance conditions or eliminate the time window between a final source check and a remote ref update.
