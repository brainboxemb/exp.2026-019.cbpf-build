---
kind: change_request
component: job
purpose: Make Behave scenarios verify observable behavior instead of parsing alone.
id: CR-082
title: Functional job and merge scenarios
status: done
requirements: [job-01, job-02, merge-01, commands-06, sys01-10]
---

# CR 082 — Functional job and merge scenarios

## Plan

- Quality plan [#104](https://github.com/brainboxemb/exp.2026-019.cbpf-build/issues/104), Q10 and Q12. Replace the four selection/parsing scenarios with five scenarios exercising production owner authorization, dispatch, shared merge eligibility, actual job adapter and retained evidence. Verify current and stale PR evidence; check that DEV merge never dispatches a job.
- Use real temporary local Git repositories and simulate only GitHub API, workflow dispatch and Woodpecker process boundaries. The scenarios do not verify native GitHub workflow execution or persisted build branches; existing hosted tests cover controller configuration and storage tests cover snapshots.
- May change jobs.feature and job_steps.py because their previous assertions did not prove the scenario names. Preserve pytest parser, job, merge and storage regressions. No production behavior or selection policy changes.
- Execute Behave, Ruff and context, with full standard source verification as appropriate. Record exact candidate evidence in the PR and subsequent change report.

## Report

- [Run 51942893422](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51942893422), source `28b10a62`: 551 native cases passed (including five Behave scenarios); Ruff, context and build/output evidence verified. [PR #108](https://github.com/brainboxemb/exp.2026-019.cbpf-build/pull/108) merged to DEV `7ed6e095`. The scenarios simulated GitHub and Woodpecker, using actual Git checkouts and production command/job code.
