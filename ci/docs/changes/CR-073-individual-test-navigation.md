---
kind: change_request
component: context
purpose: Make authored individual tests and declared requirement links visible in the navigation index.
id: CR-073
title: Individual test navigation
status: done
requirements: [sys07-07, context-07]
---

# CR 073 — Individual test navigation

## Plan

- Keep the existing eight YAML files and product/component grouping. Add individual pytest test functions and authored Gherkin scenarios to tests.yml.
- Extract source names, lines, short intent and explicit requirement IDs without imports, test collection or execution.
- Preserve reverse requirement links to named tests and distinguish file-level declarations from individual links. Do not invent coverage.
- Keep parameterized invocation counts and outcomes in existing native JUnit output. Static source analysis cannot enumerate all dynamically collected cases.
- Verify static indexing, missing intent, parametrization, class methods, scenario outlines, reverse links and existing publication compatibility. Run the existing full CI source tests and context, without MkDocs or packages.

## Report

- Added 75 missing test descriptions directly to existing test functions. No existing test assertions were changed.
- [51801343110](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51801343110): 67 documentation tests passed; Ruff required a quote-formatting correction.
- [51801901178](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51801901178), source `1f6317a6`: 473 pytest cases and four Behave scenarios passed. The generated index lists 183 CI test functions, four Behave scenarios and two example-library tests, with no missing purposes. Compared every JUnit case to its original source function: all 473 mapped to the 183 indexed CI functions, with no unused functions or unmatched execution cases. 93 authored cases have explicit individual requirement links; other cases are not claimed as requirement verification. Ruff reported two blank-line corrections, applied in the subsequent commit. Final verification must match the merged candidate.
- The index documents test intent; JUnit retains actual parameterized execution cases and outcomes. Neither the index nor a passing test count proves complete requirements coverage.
