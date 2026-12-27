---
kind: change_request
component: context
purpose: Keep each source file's data in a record and use one source catalog per checkout.
id: CR-112
title: Source records and catalog
status: done
requirements: [context-01, context-02, context-04, context-05, context-07]
---

# CR 112 — Source records and catalog

## Plan

- Replace the mutable source-file dictionaries with SourceRecord fields and methods for adding links and requirement references. SourceCatalog owns records, project roots and the requirement lookup for one checkout. Remove the intermediate load_sources tuple and Python parser wrapper.
- Classify each file using one project-root lookup. ContextIndex reads the catalog directly and passes declared tests into module formatting without copying an entire source record.
- Keep the existing file discovery, validation rules, output schema, public generate() API and test expectations. Review test_context.py, especially nested projects, duplicate IDs, invalid links and independent checkouts. No new behavior or requirements.
- Update the existing class diagram. Verify all source tests, Ruff, context and candidate manifest.

## Report

- [Final run 52076958834](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52076958834) passed 652 tests, Ruff, context and build/output checks. [PR #141](https://github.com/brainboxemb/exp.2026-019.cbpf-build/pull/141) merged DEV `c00454c3`. Initial run needed formatting. Actual index remains schema 5, 127 source files and 143 contract IDs. No test expectations changed.
