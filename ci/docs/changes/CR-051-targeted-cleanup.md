---
kind: change_request
component: cleanup
purpose: "Remove a reviewed obsolete topic branch that automatic cleanup cannot remove."
id: CR-051
title: Targeted branch cleanup
status: in-progress
requirements: [sys-19, sys-20, cleanup-02, cleanup-03, cleanup-04, commands-03]
---

# CR 051 — Targeted branch cleanup

## Plan

- Intended behavior: allow an explicit preview or apply for one named branch at its exact expected SHA, including a branch with no matching merged DEV PR. Keep automatic cleanup conservative.
- Stays the same: owner authorization, permanent/protected/generated and open-PR protection for targeted deletion, verified run retention, exact Git deletion leases, command evidence and independent handler activation.
- Levels touched: use case, system and module requirements, architecture, API, operations, source and tests.
- Affected code: planning/cleanup.py, adapters/cleanup.py, commands/request.py and commands/dispatcher.py.
- Tests: review and execute existing cleanup and remote command tests; add selected/missing/stale/protected/active/generated branch tests, preview/apply dispatch, and local CLI coverage. Keep the existing actual Git lease regression.
- Verification: run the committed PR job (full CI source pytest and Behave suites), merge separately, activate the tested command revision independently, preview and apply the two reviewed obsolete branch deletions, and verify the resulting branch list.

## Progress

- Baseline DEV `f77c722be63fe4d62be01e77f77e64e6da0f01a6`: [51148086182](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51148086182), 248 pytest tests and 4 Behave scenarios passed.
- Reviewed obsolete refs: fix/047-document-headers at df185aada1aa310b0788d3697d0ecbd4ad3cef57 is the squash merge commit of PR 46, already in DEV; feat/056-focused-ci-tests at cc8fad61ab6e23330f3846363d07d5a14a46c639 belongs to closed PR 56, superseded by the native Woodpecker test selection.

- Implemented shared targeted selection and local/remote command paths; added regression cases for safety, selection, preview and apply.

- First candidate `4802bbdd4267507e692fe20a29ff7473d21bbc54`: [51151034465](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51151034465), 278 passed, 1 failed, 4 Behave scenarios passed. The navigation test enumerated the previous four use cases. Updated that expectation and asserted the two new requirement links; no cleanup test failed.
- Include the active commands revision as an additional ancestor of the candidate so that activation can fast-forward without replacing unreviewed content or force-pushing.

## Report

Pending candidate and hosted command verification.
