---
kind: change_request
component: summary
purpose: Distinguish invalid or absent job and command evidence from actual results.
id: CR-092
title: Report evidence validation
status: in-progress
requirements: [summary-01, summary-02, sys05-04]
---

# CR 092 — Report evidence validation

## Plan

- Quality plan #104 (Q12). The summary renderer treats a missing job status as failure, a truthy non-boolean status as success, and can render invalid counts or fail on a non-mapping count field. Command evidence with an invalid status can be labeled failed or malformed nested evidence can abort reporting.
- Report absent or contradictory job results as unavailable; preserve explicit failure including the CR-086 zero-exit evidence failure. Validate counts using one shared predicate for rendering and retained record checks. Reject invalid top-level command status and request/result shape through existing incomplete-evidence reporting. Preserve valid report layout and actual observed exit code.
- Review summary and retained run-record tests. Add focused invalid-status and invalid-count cases; keep existing tests and behavior for valid evidence. Run standard source verification and context. No new report format, dependency or merge policy.

## Report

- Verification pending.
