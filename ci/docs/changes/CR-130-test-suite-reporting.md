---
kind: change_request
component: summary
purpose: Report unit, integration, Behave and library test results separately.
id: CR-130
title: Native test-suite reporting
status: done
requirements: [sys05-04, sys05-21, summary-01, summary-06]
---

# CR 130 — Native test-suite reporting

## Plan

- Preserve the existing aggregate counts and native XML paths.
- Classify produced CI pytest cases using their native file attributes. Keep Behave, library and other reports separate. Do not invent counts for absent, invalid or unclassified results.
- Retain the breakdown in job.json, the compact build record and Markdown; keep older records readable.
- Test mixed and selected suites, failed and unavailable evidence, contradictory counts and retained output. Do not change job defaults, merge rules or workflow execution.
- Qualify the exact candidate and verify the actual hosted report against native JUnit.

## Report

- Baseline DEV `ac8242ad`: 652 verified cases in [run 52287985041](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52287985041).
- [Run 52289422118](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52289422118): all 668 pytest cases and four Behave scenarios passed; context and lint rules passed. The native compact record reports 451 CI unit, 217 CI integration and four Behave cases (672 total). Corrected two formatting findings in the new tests.
- [Final candidate run 52289682976](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52289682976): 451 unit, 217 integration and four Behave cases passed (672 total), Ruff and context passed. Native JUnit counts match the compact suite breakdown; all 652 baseline cases retained and 20 new cases passed. [PR #164](https://github.com/brainboxemb/exp.2026-019.cbpf-build/pull/164) merged; candidate `5bfd28d3` and DEV squash `4dd06d03` have identical trees.
