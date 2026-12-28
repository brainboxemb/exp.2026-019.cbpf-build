---
kind: change_request
component: verification
purpose: Organize context, run evidence and job tests by behavior.
id: CR-129
title: Test module organization
status: done
requirements: [sys02-04, sys02-06]
---

# CR 129 — Test module organization

## Plan

- Separate context generation, contract links, use cases, individual test navigation and real repository checks.
- Separate run metadata, native execution history, retained evidence and structured source requests.
- Separate job execution, workflow selection and real shell result markers.
- Reuse the existing test fixtures; retain all cases, assertions and requirement IDs. Keep production code and workflow configuration unchanged.
- Replace the remaining direct dispatch mocks with the shared external CLI simulator. Use real Git revisions and an actual local squash merge; keep explicit SHA, provenance and backwards-compatible MAIN dispatch checks.
- Verify all CI tests, lint and context and compare JUnit inventories.

## Report

- Baseline DEV `eed91430`: [run 52286596949](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52286596949), 652 cases passed.
- [Initial run 52287560247](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52287560247): 647 pytest cases passed, one failed because a moved test helper was not shared. Four Behave scenarios and context passed. Share the helper, correct Ruff imports and formatting, and verify the completed direct-dispatch migration.
- [Final candidate run 52287985041](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52287985041): 432 unit, 216 integration and four Behave cases passed, plus Ruff and context. All original JUnit case names and counts match the baseline. [PR #163](https://github.com/brainboxemb/exp.2026-019.cbpf-build/pull/163) merged; candidate `51f25037` and DEV squash `ac8242ad` have identical trees. [DEV context](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52288348686) published.
