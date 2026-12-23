---
kind: change_request
component: hosted-publication
purpose: "Direct build and context storage through a reusable workflow."
id: CR-055
title: Reusable build storage
status: in-progress
requirements: [sys-08, sys-02, hosted-publication-03, hosted-publication-05, commands-06]
---

# CR 055 — Reusable build storage

## Plan

- Keep issuecomment job selection and Woodpecker unchanged. Explicit PR/DEV CI dispatch uses the reviewed commands ref, not the candidate workflow definition. Pass exact source branch, SHA, PR and mode. MAIN uses its trusted controller; the promotion gate remains read-only.
- Call storage through workflow_call and needs after the build job, even if it failed. Only storage receives write rights. Store original output and successful verified context; do not deploy Pages.
- Read native build job conclusion while the enclosing run is in progress. Retain separate controller/source identities; check current source and artifact provenance. Preserve exact attempt recovery and existing release checks.
- Pages has an independent explicit owner request for run and attempt. No polling, workflow_run dependency, scheduled scan or new service.
- Test existing source suite, command routing, trusted identity, completed/failed/missing native job, and direct storage versus Pages. Verify actual issuecomment DEV/PR run after reviewed activation.

## Progress

- Baseline DEV `66a79b03b8a447b38729e22f60220eb1bb3ce663`: [51285799328](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51285799328) succeeded. No corresponding Publication run; build/dev remained on attempt 51167190252. Trigger configuration and default branch checked. Internal GitHub cause is not proven.
- Owner confirmed automatic build and context storage; Pages independent. Requirements and architecture updated before implementation.

- Implemented native dependency, exact source/controller separation, job-level result validation, context storage and independent Pages command. Retained existing recovery and release paths. Candidate source verification is required before command activation.

- First candidate [51289881270](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51289881270): 322 pytest passed, 3 context tests failed, 4 Behave scenarios passed. The new command requirement had a list parent instead of the required single system requirement. Correct the documentation metadata; retain all tests.

## Report

Pending implementation and verification.
