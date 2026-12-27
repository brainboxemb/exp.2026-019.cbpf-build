---
kind: change_request
component: hosted
purpose: Read timing for one GitHub run through a separate object.
id: CR-107
title: Hosted run timing object
status: in-progress
requirements: [hosted-01, sys05-07, sys05-08]
---

# CR 107 — Hosted run timing object

## Plan

- RunTiming holds the repository, run ID and optional attempt. Separate job pagination from calculating the report. An unspecified attempt is resolved anew on each read.
- Keep collect(), CLI and output fields unchanged. Keep elapsed() as a small stateless calculation. Preserve missing timestamps and overlapping-job behavior.
- Review test_hosted_timing.py and remote command tests. Preserve every existing assertion. Add independent-request and paginated overlapping-job tests. Verify lint, pytest, Behave, context and exact candidate evidence.

## Report

- Verification pending.
