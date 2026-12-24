---
kind: change_request
component: context
purpose: "Simplify context source classification and contract collection."
id: CR-065
title: Context source classification
status: done
requirements: [context-01, context-02, context-03, context-04, context-05]
---

# CR 065 — Context source classification

## Plan

- Use one source-section classifier for discovery, parsing, typed relation validation and record paths. Keep the product boundary, accepted source paths and output schema unchanged.
- Simplify repeated contract ID and test-reference handling where the semantics are identical. Keep authored versus candidate links distinct, preserve the existing validation and ordering.
- Keep the current module and public entry points. No new dependencies or package layers.
- Review context generation tests; retain existing assertions. Execute full pytest and Behave, context and HTML. Compare generated output with the previous revision for unchanged source records.

## Progress

- Baseline DEV `c7b7decb9bc632fb97789cabb0f4a33e7f9e06ec`: PR #78 passed 386 tests and scenarios with both explicit selection and root custom job. Context generator: 716 lines (34613 characters).

## Report

- [51435324941](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51435324941): 387 tests and scenarios passed; context and HTML generated. PR #79 merged to DEV at 4ef32bec7f632817d12b3e67e3c5fa366e3520e1. Exact comparison of all unchanged generated records was not performed.
