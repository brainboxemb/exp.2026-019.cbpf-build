---
kind: change_request
component: verification
purpose: Verify previously unlinked system requirements for source execution, test isolation and MAIN merge.
id: CR-075
title: System source verification
status: in-progress
requirements: [sys01-02, sys01-04, sys02-01, sys02-02, sys02-03, sys02-04, sys02-05, sys02-06, sys02-07, sys02-08, sys02-09, sys02-10, sys03-03, sys05-06]
---

# CR 075 — System source verification

## Plan

- Run the actual source CLI without installed site packages.
- Exercise local pytest directory, file, function and parameter selection using the existing source tests. Execute a selected real Git integration test with Git transport restricted to local files. Verify default CI collection excludes consumer tests.
- Check hosted source execution and independent native test workflow configuration. Reuse existing MAIN merge allow/refuse tests and add an exact run/attempt report test.
- Distinguish configuration assertions from actual hosted behavior and local file-only Git from a suite-wide network sandbox. A direct traceability link does not establish full acceptance coverage.
- Run lint, pytest, Behave and context. Use the resulting native reports for full-suite evidence. Do not build HTML or packages.

## Report

- Verification pending.
