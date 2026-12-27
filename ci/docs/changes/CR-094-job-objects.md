---
kind: change_request
component: job
purpose: Put the job request, execution and result in a class.
id: CR-094
title: Job execution class
status: in-progress
requirements: [job-01, job-02, job-03, job-04, job-06]
---

# CR 094 — Job execution class

## Plan

- The owner requested an object-oriented CI tool. Start with execution/job.py. One JobExecution object represents a single build; it holds the input paths, requested commit, selected mode and result. Split its execution into checkout check, selection, Woodpecker invocation and report writing. Use RunRecorder as a separate object.
- Preserve execute_job and CLI signatures, errors, checks, workflow files and output format. No new dependencies or inheritance hierarchy. Keep stateless parsing functions. No requirement behavior change.
- Update the existing job architecture with a class diagram and the coding standard. Review all callers, including CLI and Behave, and run all existing tests without changing assertions. Add a two-object test for independent requests and results.
- Run lint, pytest, Behave and context. Verify the generated job requirement links and inspect the actual retained report. Merge only the verified candidate to DEV.

## Report

- Verification pending.
