---
kind: change_request
component: context
purpose: Keep each source file's data in a record and use one source catalog per checkout.
id: CR-112
title: Source records and catalog
status: in-progress
requirements: [context-01, context-02, context-04, context-05, context-07]
---

# CR 112 — Source records and catalog

## Plan

- Replace the mutable source-file dictionaries with SourceRecord fields and methods for adding links and requirement references. SourceCatalog owns records, project roots and the requirement lookup for one checkout. Remove the intermediate load_sources tuple and Python parser wrapper.
- Classify each file using one project-root lookup. ContextIndex reads the catalog directly and passes declared tests into module formatting without copying an entire source record.
- Keep the existing file discovery, validation rules, output schema, public generate() API and test expectations. Review test_context.py, especially nested projects, duplicate IDs, invalid links and independent checkouts. No new behavior or requirements.
- Update the existing class diagram. Verify all source tests, Ruff, context and candidate manifest.

## Report

- Verification pending.
