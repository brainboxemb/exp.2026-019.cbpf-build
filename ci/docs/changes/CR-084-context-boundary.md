---
kind: change_request
component: context
purpose: Separate source discovery and validation from compact navigation output.
id: CR-084
title: Context source and index boundary
status: done
requirements: [context-01, context-02, context-03, context-04, context-05, context-06, context-07]
---

# CR 084 — Context source and index boundary

## Plan

- Quality plan [#104](https://github.com/brainboxemb/exp.2026-019.cbpf-build/issues/104), Q08. The 1,049-line context.py handles Git discovery, source format parsing, relationship validation, output compaction and replacement. Move discovery, parsing and validation to context_sources.py; keep output schema, compaction, staging and CLI in context.py. Keep generate(root) and all eight generated files unchanged.
- Classify each visible input once; remove one unused intermediate field and the single-use tuple helper. Keep all supported input formats, project-local IDs, exact source identity, relationship validation and failure preservation. No new dependency or generated schema.
- Review context source/index tests, including malformed inputs, test cases, relationship validation and actual repository navigation. May change test module metadata to link both actual software files; no test assertions or existing behavior change. Execute full source verification and context generation. Compare navigation output and file sizes; the architectural split does not prove a fresh agent is more efficient.

## Report

- [Run 51944156414](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51944156414), source `a581e4e1`: all 551 native cases, Ruff and context passed; output evidence verified. [PR #110](https://github.com/brainboxemb/exp.2026-019.cbpf-build/pull/110) merged DEV `92d9f701`. Index remains schema 5 (124 source records, 143 contracts, eight generated files). context.py reduced from 1,049 to 328 lines; the new source reader is 756 lines, a net increase of 35 lines across both modules. This separates responsibilities; it is not evidence of lower total complexity or faster agent work.
