---
kind: change_request
component: verification
purpose: Organize public command scenarios by operation and share real Git fixtures.
id: CR-124
title: Command test organization
status: done
requirements: [sys02-04, sys02-06, sys03-02, sys03-03, sys03-04, sys03-05, sys03-06, sys03-07]
---

# CR 124 — Command test organization

## Plan

- Split the public command integration tests by operation rather than maintain one large test_commands.py. Preserve existing assertions and test functions. Keep the recovery/publication independence scenario together.
- Separate direct component dispatch tests from full CLI scenarios. Move tests that replace merge, dispatch or cleanup operations to the unit suite.
- Run the existing local cleanup use case using the shared mock CI environment and actual Git deletion instead of replacing the internal deletion function. Preserve checks for merged, unmerged, protected and open-PR branches.
- Review gaps in the public command scenarios against existing requirements, especially failed job execution, dispatch provenance and the DEV-to-MAIN merge path. Exercise local Git and simulated external calls rather than create real GitHub releases or merges.
- Update current test instructions and context; close CR-123 using its verified result. Do not change production code, requirements, dependencies or workflow defaults.
- Verify with the established PR job selecting ci-lint, ci-pytest, ci-behave and context. Compare actual case results with the baseline and record the exact revision.

## Progress

- Baseline: DEV `ff8b8c8e`, verified as candidate `9674bd60` in [run 52123231138](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52123231138), 643 pytest cases and four Behave scenarios.
- Split command cases into eight files, move four mocked routing functions into unit/application and retain the other direct dispatch cases under integration/application. Reuse mock_ci for local cleanup.

## Report

- [Initial run 52125594144](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52125594144): all 643 pytest cases and four Behave scenarios passed; context passed. Corrected four formatting/import findings.
- Improve the simulated dispatch handoff: check out the requested remote branch, pass the exact requested SHA and event metadata, and verify provenance in job.json. Test native failure and a changed checkout.
- Add successful MAIN promotion, a rejected candidate, and verification-dispatch failure after merge. The simulated GitHub merge API creates an actual two-parent commit in the local remote; the real application selects the method and dispatches verification.
- [Run 52126165314](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52126165314): all 648 pytest cases and four Behave scenarios passed; context and lint rules passed. Ruff formatting identified three remaining changes in two test files. Applied the formatting without changing assertions.
- [Final candidate run 52126340363](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52126340363): 365 unit, 283 pytest integration and four Behave cases passed; Ruff and context passed. Candidate `767fe1b2` and DEV squash `69f6412b` have identical trees. [PR #158](https://github.com/brainboxemb/exp.2026-019.cbpf-build/pull/158) merged; [DEV context](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52126532519) published.
