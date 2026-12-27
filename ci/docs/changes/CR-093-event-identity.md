---
kind: change_request
component: recorder
purpose: Preserve the structured event identifier separately from the native source event.
id: CR-093
title: Structured event identity
status: done
requirements: [recorder-01, job-02, sys05-07]
---

# CR 093 — Structured event identity

## Plan

- Quality plan #104 (Q12). The actual [PR #117 retained event log](https://github.com/brainboxemb/exp.2026-019.cbpf-build/blob/build/pr-117/logs/events.jsonl) contains job_started followed by workflow_dispatch instead of job_finished. The recorder's caller fields override its event identifier.
- Reserve event and time in RunRecorder; reject an overriding caller field. The job completion event keeps the GitHub event under source_event without modifying job.json or the native report schema. Keep the existing event payload and timestamp convention.
- Extend the existing successful/failed native invocation regression to check actual structured start and completion records. Check that either reserved field is rejected without modifying an existing event stream. No new log stream, dependency or feature.
- Verify the source suite and context; inspect actual retained event logs from the candidate and integrated DEV.

## Report

- [Final run 52063237024](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52063237024), source `fe7f3acb`: 590 native cases, Ruff, context and build/output evidence passed. [PR #119](https://github.com/brainboxemb/exp.2026-019.cbpf-build/pull/119) merged DEV `227b3c5e`. The actual retained event log contains job_started and job_finished; the latter records source_event=workflow_dispatch. Initial verification passed the tests and required one formatting correction.
