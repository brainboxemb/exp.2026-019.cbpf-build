---
kind: change_request
component: context
purpose: Make authored individual tests and declared requirement links visible in the navigation index.
id: CR-073
title: Individual test navigation
status: in-progress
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

- Verification pending.
