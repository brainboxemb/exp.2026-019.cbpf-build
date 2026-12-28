---
kind: change_request
component: verification
purpose: Verify that native pytest collection and the source navigation index identify the same authored tests.
id: CR-134
title: Test index consistency
status: done
requirements: [context-05, context-07, sys07-03, sys07-07, sys02-07]
---

# CR 134 — Test index consistency

## Plan

- Compare the retained full JUnit result and context index from the same verified CR-132 revision. Record discrepancies rather than invent requirement links.
- Extend the existing source selection regression. Export actual collected pytest node IDs and requirement properties through an explicitly loaded test-support plugin. Check the disjoint unit/integration union and compare every source function and its requirement properties with the generated source index. Do not execute the full suite recursively.
- Add direct software targets to four integration modules whose assertions exercise Python modules. Add the actual job definition and YAML loader targets to the existing unit header. Configuration-only tests do not acquire a misleading Python module link.
- Close CR-133 with its verified result. No production code, requirements, dependencies or workflows change.
- Qualify the exact candidate using lint, pytest, Behave and context. Compare native results and generated navigation at the same revision.

## Report

- Baseline DEV `8083a349`; [CR-133 verification](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52295307961) passed lint and context.
- Full retained CR-132 evidence, [run 52294405031](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52294405031): 673 native pytest cases map to all 254 statically indexed pytest functions; no missing functions or mismatched requirement IDs.
- [Final candidate run 52296143384](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52296143384): 451 unit, 222 integration and four Behave cases passed (677 total), Ruff and context passed. All 673 native pytest cases agree with the 254 indexed functions and their exact requirement IDs; all four native Behave scenarios match the authored tags. [PR #168](https://github.com/brainboxemb/exp.2026-019.cbpf-build/pull/168) merged; candidate `b5d3279c` and DEV `b5bccd20` have identical trees.
