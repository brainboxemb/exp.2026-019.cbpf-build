---
kind: change_request
component: verification
purpose: Reduce redundant test preparation and check the complete command arguments once.
id: CR-115
title: Test efficiency — shared context and command cases
status: done
requirements: [context-02, context-04, context-05, context-07, commands-03, commands-05, commands-07]
---

# CR 115 — Test efficiency

## Baseline

[DEV run 52078016997](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52078016997), source `16b00f30`:

- 647 pytest cases from 241 test functions, plus 11 Behave cases. Parameter combinations are not independent test designs.
- Pytest wall time 16.825 s; sum of JUnit case times 15.859 s. The two documentation files account for 6.784 s of case time.
- Five read-only checks each generate the full repository index. Their case times total 3.859 s; the separate context job also generates its own output. Tests using mutable fixture checkouts cover different behavior and must stay isolated.
- The 22 action-only valid-command cases overlap with 11 cases checking typed arguments and report fields. The 32 malformed-command cases and 18 merge refusal cases check important boundaries; do not remove them to lower the count.

## Plan

- Review and execute test_context.py and test_remote.py. The only test changes are to share the real-checkout CLI generation in one module-scoped fixture, preserving the five distinct sets of assertions, and replace the two positive syntax tables with one table checking the typed parameters and original report for every previously covered syntax form. Retain the representative values for each syntax; remove equivalent numeric ID and version-tag variations. No production code, requirements or safety checks change.
- Keep all independent temporary-checkout tests, invalid-command cases, real Git tests and merge refusal cases. Keep normal native JUnit results and direct requirement links.
- Verify lint, pytest, Behave and context. Compare actual case count, pytest wall time and the sum of the five real-checkout test durations with baseline. A single runner measurement is indicative, not a statistically established speedup.
- Evaluate further candidates by failure detection, not number of cases. A separate controlled mutation experiment should check whether tests detect deliberately broken behavior; do not add mutation runs to the standard CI job.

## Report

- [Final run 52084062288](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52084062288) passed 649 tests, Ruff, context and build/output checks; [PR #144](https://github.com/brainboxemb/exp.2026-019.cbpf-build/pull/144) merged DEV `43d3e018`. Five shared context checks took 0.740 s versus 3.859 s; pytest JUnit wall time 8.539 s versus 16.825 s on different runners. First run needed one formatting correction.
- [Isolated mutation run 52086900569](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52086900569): all 22 old action-only tests passed despite changing cleanup apply to preview; the typed test detected the fault. The draft PR #145 was closed without merging.
