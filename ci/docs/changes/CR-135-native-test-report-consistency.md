---
kind: change_request
component: summary
purpose: Read native XML once and refuse unsupported per-suite classifications.
id: CR-135
title: Native test report consistency
status: in-progress
requirements: [summary-01, summary-06, sys05-04, sys05-21]
---

# CR 135 — Native test report consistency

## Plan

- Reproduce two observed gaps in the native report reader: leaf suites whose mismatched case outcomes cancel in the aggregate, and an XML report with an unsupported encoding.
- Read each XML file once during result collection. Use the same parsed leaf suite counts for the aggregate and the layer breakdown. Only classify the CI pytest cases when each leaf's individual outcomes agree with its own counts.
- Keep valid aggregate counts for older or incomplete per-case evidence, and report unclassifiable cases without guessing. Preserve available results from other XML files if a file cannot be read.
- Preserve the existing public count functions, report paths, saved keys and workflow selection. No dependency or merge-policy change.
- Qualify the exact candidate and compare its full JUnit inventory and summary to the baseline.

## Report

- Baseline DEV `b5bccd20`: [run 52296143384](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52296143384), all 677 cases passed.
- [Regression run 52300126951](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52300126951) against the original reader: both new regressions failed as intended; 19 existing cases passed. Contradictory leaf outcomes were classified as valid layers and the unsupported encoding raised LookupError.
- [Run 52300472035](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52300472035): all 676 pytest cases and four Behave scenarios passed; context and lint rules passed. Applied the single reported Ruff formatting correction.
- Final candidate verification pending.
