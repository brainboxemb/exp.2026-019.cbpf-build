---
kind: change_request
component: merge
purpose: Place merge eligibility in one component shared by local and remote callers.
id: CR-079
title: Shared merge evidence checks
status: in-progress
requirements: [sys03-01, sys03-02, sys03-03, sys03-04, merge-01]
---

# CR 079 — Shared merge evidence checks

## Plan

- Quality plan [#104](https://github.com/brainboxemb/exp.2026-019.cbpf-build/issues/104), Q02 and the same-repository part of merge correctness. Baseline DEV `4fc3c71a`: remote dispatcher checks successful current DEV evidence but the local merge entry point does not. The common merge operation must own the existing checks. Use one PR read, a retained-record read for DEV, and the same exact-head guard at mutation. Keep MAIN candidate checks and post-merge dispatch behavior.
- Do not invent a new qualification gate: successful targeted job evidence is currently accepted. Distinguish this from full standard verification in the existing operations/architecture documents. Q01 (which verification is sufficient to merge) remains an explicit policy decision. No branch protection changes, new dependencies or MAIN promotion.
- Affected code: dispatcher merge branch, repository/merge/operation.py and policy.py. Remove dispatcher-specific precheck; reuse the existing retained-record fields.
- Tests: review merge route, remote and local merge tests. Execute matching evidence, stale/mismatched/failed evidence, missing evidence via local CLI, explicit and resolved heads, preview/no write, cross-repository rejection, MAIN check and post-merge dispatch regressions. May change test mocks and fixtures whose owner or contract changed; retain existing observable route, exact SHA, preview and dispatch assertions. Run full source verification and context once on the final candidate (no HTML/packages).

## Progress

- Shared merge check implemented in the merge component; local and remote requests now invoke the same operation. No automatic selection of qualification workflows introduced. Tests updated at the affected boundary. Verification pending.

## Report

- Pending exact candidate verification.
