---
kind: change_request
component: verification
purpose: Explain test files and remove duplicate or implementation-only checks.
id: CR-122
title: Clear behavioral tests
status: done
requirements: [job-03, job-04, cleanup-01, cleanup-04, sys01-06, sys01-07, sys01-08, sys01-13]
---

# CR 122 — Clear behavioral tests

## Plan

- Complete the review of CI pytest test bodies, with emphasis on mocked interfaces, duplicate execution and hardcoded internal properties. Keep the executable GitHub and Woodpecker configuration checks where they cover documented trigger, retention, authorization, source or reporting behavior. Preserve real local Git tests, refusal paths, exact run identity and all distinct input boundaries.
- Add a short comment block at the start of each remaining CI test file explaining its subject, how the tests are exercised and which external dependencies are simulated. Keep the YAML navigation header separate. Comments explain the tests, not new requirements.
- In test_job.py, replace the five mocked CLI forwarding cases with calls through the real CLI in the existing five job execution cases. Remove the duplicate MAIN selection test. Run explicit workflow selection through the real CLI, retain its existing output assertions and the conflicting-mode refusal.
- Remove the mocked application object identity-only cleanup case and duplicate local preview case. The real Git cleanup use case and remote preview/targeted tests cover these behaviors. Add the saved report assertion to the existing real Git use case. Remove the internal cleanup enum inventory test; actual generated build/doc/run cleanup decisions are covered by existing tests. Keep all safety boundaries and direct application failure/runner report tests.
- No production code, policy, workflow, requirement or dependency changes. No replacement repository housekeeping scripts. Review and execute the full test suite, Ruff and context and verify the exact candidate. Measure cases removed; passing tests alone are not proof of unchanged mutation coverage.

## Report

- [PR #153](https://github.com/brainboxemb/exp.2026-019.cbpf-build/pull/153), [run 52101888290](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52101888290): 635 tests passed (624 pytest and 11 Behave), zero failures, errors or skips; Ruff, context and stored output checks passed on the first run. Merged DEV `f20d664f` with the exact verified source tree.
- Nine duplicate or implementation-only cases removed in this change, 19 since CR-120 (654 to 635). All 25 CI test files now explain their subject and test setup in a file-level comment. The actual CLI now exercises the five job definitions and explicit selections in the existing job tests.
- No production code, policy, requirement, workflow or dependency changes. Workflow configuration safety checks and real Git cases remain. The consumer example's tests are unchanged.
- Limit: the review and successful execution do not establish an exhaustive mutation score. No claim is made that every remaining case is indispensable.
