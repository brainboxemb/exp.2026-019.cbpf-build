---
kind: change_request
component: ci
purpose: "Index numbered use-case groups and validate system requirement parents."
id: CR-047
title: Use-case navigation and traceability
status: in-progress
requirements: [sys-03, context-02]
---

# CR 047 — Use-case navigation and traceability

## Plan

Adopt the level-0 documentation format in PR 57. Extend only the existing context generator. No second parser, repo_map.py, CI execution changes or job.yml implementation.

- Validate group filenames, unique group numbers per product, required fields, case IDs, steps, optional alternatives and exception labels.
- Allow a system requirement to name one use case or a list of use cases in parent. Existing requirements without an assigned use case remain valid. Module parents retain the existing system requirement or architecture rules.
- Generate source records and case contract records using the existing product-scoped paths. Derive system requirements and explicitly declared tests; make missing relationships visible in each group record. Do not copy entire documentation files.
- Keep existing context output replacement and legacy contract support.

Affected code: ci/ci_tools/reporting/context.py. Review ci/tests/documentation/test_context.py and existing context publication tests. Add focused fixture tests for valid relationships, multiple parents, independent products, missing links, malformed groups and unknown parents. Execute full candidate CI and integrated DEV verification. Do not alter unrelated test expectations.

## Progress

- Baseline DEV d818352546836f62de2bef4205c57c1c673d58b2 passed [51053143593](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51053143593).
- Documentation migration committed at 5ca4b895bea22f27fdf528d0dfa7b7071c16c0a4.

- Implemented use-case indexing and system parent validation in 682aeb0397e849a681eedd6bf6652202c4f47744. Added fixture and repository checks for the new contract.

## Report

Candidate verification pending. No local execution claimed.
