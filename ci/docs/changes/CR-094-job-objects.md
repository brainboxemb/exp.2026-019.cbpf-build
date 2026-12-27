---
kind: change_request
component: job
purpose: Put the job request, execution and result in a class.
id: CR-094
title: Job execution class
status: done
requirements: [job-01, job-02, job-03, job-04, job-06]
---

# CR 094 — Job execution class

## Plan

- The owner requested an object-oriented CI tool. Start with execution/job.py. One JobExecution object represents a single build; it holds the input paths, requested commit, selected mode and result. Split its execution into checkout check, selection, Woodpecker invocation and report writing. Use RunRecorder as a separate object.
- Preserve execute_job and CLI signatures, errors, checks, workflow files and output format. No new dependencies or inheritance hierarchy. Keep stateless parsing functions. No requirement behavior change.
- Update the existing job architecture with a class diagram and the coding standard. Review all callers, including CLI and Behave, and run all existing tests without changing assertions. Add a two-object test for independent requests and results.
- Run lint, pytest, Behave and context. Verify the generated job requirement links and inspect the actual retained report. Merge only the verified candidate to DEV.

## Report

- [Final run 52065587403](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52065587403), source `70fec3cc`: 591 tests, Ruff, context and build/output checks passed. [PR #123](https://github.com/brainboxemb/exp.2026-019.cbpf-build/pull/123) merged DEV `f13c7523`. Original assertions retained; one added two-instance test passed. First run needed a formatting correction.
