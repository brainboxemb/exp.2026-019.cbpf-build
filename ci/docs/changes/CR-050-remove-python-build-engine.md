---
kind: change_request
component: ci
purpose: "Remove Python build selection and execution in favor of Woodpecker."
id: CR-050
title: Remove redundant Python build engine
status: in-progress
requirements: [sys-01, sys-09, sys-14, job-01, job-02]
---

# CR 050 — Remove redundant Python build engine

## Plan

Remove build.yml, task model, planner, impact analysis, command-vector adapter, executor and scheduler benchmark, including their obsolete tests and requirements. Keep the existing job adapter and native workflows. Extract the shared YAML loader and preserve the merge policy, process logging, context, repository commands, publication and release verification.

DEV and PR requests execute only job.yml. Preserve the existing MAIN promotion gate and full output contract using an explicit native MAIN job definition. Packaging belongs only to that separately defined job, not ordinary development. No fabricated individual task results: keep aggregate job evidence and verified file inventories. Retained historical run.json records remain readable by publication and release consumers, without retaining their executor.

Update source documentation, APIs and workflow headers with the intended design. Remove superseded contracts, never reuse their IDs. Preserve regression tests for retained functionality; replace obsolete planner scenarios with behavior of the job request boundary.

## Verification

Run the candidate's committed job via the independent command listener; inspect actual results, context validation and native test evidence. Check MAIN verification separately before promotion. Verify publication and release consumers against job evidence and older retained evidence. Merge DEV separately; do not activate unverified command implementations.

## Progress

- Baseline DEV 2a09ae10ea854ae52ad018ff0953b67f3966c2d9. Independent job execution and command activation are verified in CR-048 and CR-049.

- Removed the planner, task model, executor, Python project commands, build.yml and scheduler comparison. Replaced legacy selection tests with job request tests. Native job evidence and verified publication/release readers implemented; historical evidence reads preserved.

## Report

- Initial candidate `130b3aac2aefdecc808ee9c8eb5b1b6c77bd818e`: [51142139197](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51142139197), 244 pytest tests and 4 Behave scenarios passed; no wheels or HTML. Report and diagnostics uploaded.
- Candidate `e52ed57c18eccf2d7f16393e8d3ac113a0cd1a47`: [51142722139](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51142722139), 248 pytest tests and 4 Behave scenarios passed.
- Simplify ci.yml: install Woodpecker with one local composite action, retain native artifacts with another, and remove the promotion-only duplicate staging operation. The native packaging workflow checks its own output; explicit stage, release and publication validation remain. Final candidate verification pending.
