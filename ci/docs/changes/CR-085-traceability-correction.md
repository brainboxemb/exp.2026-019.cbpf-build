---
kind: change_request
component: context
purpose: Correct concrete gaps in requirement-to-implementation navigation without claiming unverified coverage.
id: CR-085
title: Traceability and activation contract corrections
status: done
requirements: [cli-01, commands-01, commands-02, commands-04, hosted-01, hosted-publication-02, hosted-publication-08, job-03, recorder-01, summary-01, summary-02, summary-03, sys04-04, sys05-04, sys05-13]
---

# CR 085 — Traceability and activation contract corrections

## Plan

- Quality plan [#104](https://github.com/brainboxemb/exp.2026-019.cbpf-build/issues/104), Q06/Q07. Inspect the missing implementation links in the generated DEV index from run 51943914525. Link actual owning Python functions or classes where the implementation was confirmed; do not attach workflow-owned contracts to unrelated Python functions. Document the two workflow-owned source locations explicitly.
- Clarify that independent command activation is an explicit owner-reviewed, guarded ref update, not an automated verification gate. Correct the recorder purpose and the missing/invalid output distinction to match actual reporting. Preserve chosen public job file names, behavior and existing requirements.
- No executable behavior, new feature, test assertion or generated schema change. Review source contracts and generated traceability; run Ruff, context and relevant source tests. Keep unresolved coverage visible, including the partial hosted test use case and workflow-only implementation links.

## Report

- [Candidate 51944572677](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51944572677): 546 pytest cases, Ruff and context passed. [PR #111](https://github.com/brainboxemb/exp.2026-019.cbpf-build/pull/111) merged DEV `13fda671`. [Integrated run 51944873400](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51944873400) passed all 551 native cases, Ruff and context, with verified output. 41 of 43 module contracts have indexed implementation links; the other two are workflow-owned. No runtime changes.
