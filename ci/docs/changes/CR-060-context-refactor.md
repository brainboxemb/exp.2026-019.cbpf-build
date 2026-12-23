---
kind: change_request
component: context
purpose: "Separate source reading, relation validation and index writing within the existing context generator."
id: CR-060
title: Context generator refactoring
status: done
requirements: [context-01, context-02, context-03, context-04, context-05]
---

# CR 060 — Context generator refactoring

## Plan

- Separate the long index-building routine into readable phases: read source and declarations, validate contract IDs, validate typed software links, resolve reverse links, emit the index.
- Keep existing module location, public entry points, generated schema, file names, output order, validation behavior and dependencies. No extra parser, class hierarchy or service.
- Review context generator and its documentation tests; execute the full existing pytest and Behave suite without changing behavioral assertions. Verify a generated PR context.

## Progress

- Baseline DEV `2b63eb41fe3df9fa0914352d725f2437a5ad9833`: documentation-only PR #73 passed [51358112793](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51358112793), 363 pytest and 4 Behave. The context generator has 682 lines and the central index routine spans 176 lines.

## Report

- [51365411846](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51365411846): 367 tests passed, PR context published; PR #74 merged to DEV at b2f37764c1927746f845e3361a6a09787e34a922.
- [51366361788](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51366361788): integrated verification successful.
