---
kind: change_request
component: dispatcher
purpose: Separate command authorization, execution and workflow requests.
id: CR-101
title: Command handler and workflow objects
status: done
requirements: [commands-02, commands-04, commands-05, commands-06, commands-07, commands-09]
---

# CR 101 — Command handler and workflow objects

## Plan

- CommandHandler owns one event and its report. CommandExecutor owns the repository and output recorder and delegates to the existing operations. JobDispatch holds the resolved source and mode. WorkflowDispatch constructs the gh arguments for CI and Pages in one place.
- Preserve the existing command and report formats, exact GitHub checks, native subprocess arguments and independent MAIN workflow support. Keep the existing function entry points for current callers. Do not introduce a second authorization path or change merge/cleanup policies.
- Review test_remote.py and the job Behave scenarios. Keep existing assertions; add tests for independent handlers and workflow requests. Update the class diagram and verify lint, pytest, Behave, context and exact candidate evidence.

## Report

- [Run 52070393001](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52070393001), source `546f6d2c`: 637 tests, Ruff, context and build/output checks passed on the first attempt. [PR #130](https://github.com/brainboxemb/exp.2026-019.cbpf-build/pull/130) merged DEV `b13639a1`. Independent handlers and job inputs verified; original command assertions retained.
