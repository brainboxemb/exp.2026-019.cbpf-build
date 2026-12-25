---
kind: change_request
component: storage
purpose: Preserve independent workflow output and rotate build logs.
id: CR-072
title: Workflow output and build log retention
status: planned
requirements: [sys06-02, sys06-03, sys06-04, sys06-06, sys06-09, sys06-13, sys06-14, sys06-15, sys06-16, sys06-17, sys06-18, sys06-19, sys06-20]
---

# CR 072 — Workflow output and build log retention

## Plan

- Store the latest output per executed workflow, separately for each PR, DEV and MAIN.
- Preserve other workflow output, including when a job runs a single test or only generates navigation.
- Retain up to ten combined build logs per PR, DEV and MAIN, ordered by original run and attempt.
- Preserve exact source identity, workflow selection, parameters and actual outcome. Do not infer individual workflow success from an aggregate result.
- Keep existing trusted source checks, exact ref leases, independent publication, merge/release evidence and 30-day artifact retention.
- Define workflow ownership, native per-workflow outcome evidence, partial failure handling and migration of current build branches before changing storage code.
- Verify single-workflow updates, multi-workflow jobs, failure, unexecuted workflows, different revisions and test selections, ten-log rotation, duplicate recovery, older recovery, concurrent updates and exact-attempt merge/release evidence.

## Progress

- Requirements and proposed layout recorded. No runtime changes. The existing job-wide snapshot remains in use until implementation is verified.

## Report

- Documentation verification only; runtime acceptance remains open.
