---
kind: change_request
component: request
purpose: Parse command arguments once into typed objects and use them in execution.
id: CR-098
title: Typed command arguments
status: in-progress
requirements: [commands-03, commands-04, commands-05, commands-06, commands-07, commands-08, commands-09]
---

# CR 098 — Typed command arguments

## Plan

- Replace the large compound condition in request.py with argument classes for job, merge, cleanup, attempt and release. Decode IDs, mode and expected SHA once. Request keeps its original command fields for reporting.
- Change the dispatcher to use named fields instead of reinterpreting argument positions. Preserve all supported syntax, authorization, exact source checks, subprocess argument lists and command.json format. Keep the existing parse and execute_request entry points. No YAML dependency in the active command handler.
- Review test_remote.py, Behave job scenarios and report tests. Preserve every existing assertion. Add direct tests for typed parameters and the unchanged report for every command type.
- Update the commands architecture with a class diagram. Run lint, pytest, Behave and context. Merge only the verified candidate to DEV.

## Report

- Verification pending.
