---
kind: change_request
component: <owning component>
purpose: <concise change purpose>
id: CR-<nr>
title: <short title>
status: planned
requirements: [<id>]
---

# CR <nr> — <short title>

## Plan
<!-- Fill in before the first code change. Do not edit afterwards. -->
- Intended behavior: <what changes, 2-4 sentences>
- Stays the same: <contracts and behavior that must not change>
- Levels touched: <system requirements / architecture / module requirements / design / code>
- Affected code and callers: <paths, symbols, dependencies and external effects>
- Design decision: <standard component considered, chosen approach and reason; omit if not relevant>
- Tests:
  - Review: <tests that touch this behavior>
  - Execute: <tests that must keep passing>
  - May change: <test + reason: changed contract, incorrect assertion, or consolidation with equivalent coverage>
- Verification: <exact commands>

## Progress
<!-- Append only. One line per milestone or surprise. -->
- <date time> Baseline: <actual command and result on exact SHA, or reason reproduction is unavailable>.

## Report
<!-- Fill in at the end. -->
- Commands and results: <command: result, revision <sha>>
- Changed tests: <which, and whether the plan listed them>
- Deviations from the plan: <or "none">
- Open risks: <or "none">
