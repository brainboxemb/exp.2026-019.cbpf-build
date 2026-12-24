---
kind: change_request
component: ci
purpose: Store local build output on the same runner, removing the second CI job.
id: CR-068
title: Single CI job
status: in-progress
requirements: [sys-08, sys-21, hosted-publication-03, hosted-publication-05, commands-06]
---

# CR 068 — Single CI job

## Plan

- Execute and store owner-authorized same-repository CI work on one runner, with repository contents write permission for the combined job. Do not extend execution to fork PRs. The owner accepts the same-repository build as trusted code; command authorization and exact source checks remain.
- Store existing local output directly, without a second checkout, Python setup or artifact download. Keep native artifacts for exact historical recovery, release and Pages.
- Record the actual build phase outcome separately from storage success. Recover old two-job attempts and new single-job attempts using their native evidence.
- Keep stale-source checks, generated-ref leases, manifest validation, failed-build records and independent Pages publication.
- Review workflow contract tests and storage/run-record tests; change only expectations for the explicitly replaced job layout. Add local-output and single-job outcome regressions. Run full source verification, lint, context and docs before activation.
- Benchmark the old and new native runs on comparable job selections. Activate the reviewed commands ref separately after verification.

## Progress

- Baseline DEV `5a32161d546501c0c84650e0103c0d862b98a9c9`: [51554060906](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51554060906), 406 tests and scenarios passed. The reported example shows a 42 s build job and 19 s storage job.

## Report

Pending verification.
