---
kind: change_request
component: context
purpose: "Compact module navigation and sorted metadata names."
id: CR-058
title: Compact context records
status: in-progress
requirements: [sys-03, context-03, context-04, context-05]
---

# CR 058 — Compact context records

## Plan

- Prefix all generated catalogs and the context manifest with an underscore. Use schema 3 and preserve publication compatibility for earlier snapshots.
- Emit a concise module record per component: source path, short purpose, public signatures, requirement IDs, original document links and deduplicated test paths. Keep precise traceability and test case details in the existing requirement and test records. Do not copy entire module metadata or docstrings.
- Update the navigation instructions, requirements and tests. Verify the full suite, then generate context on integrated DEV and compare the actual module record size.

## Progress

- Baseline DEV `fea62626636e5c372c7dd83ea20042a0a16e8250`: [51339650457](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51339650457) passed 348 pytest and 4 Behave; [51340046038](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51340046038) published schema 2. Updated contract and navigation instructions.

- Owner requested direct test-to-software traceability independently of requirements. Extend existing subject metadata to support multiple source files and derive direct reverse links. Validate source paths; distinguish requirement-derived tests from direct tests. Use run-record as the concrete example without changing existing test behavior.

- First candidate [51342997160](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51342997160) failed four context tests because existing general subject metadata included a directory. Owner agreed to typed relations instead. Preserve general subject navigation and use tests/tested_by for direct verification, implements/verifies for contracts and depends_on/used_by for explicit software dependencies. Existing parent and function-level contract annotations remain valid.

## Report

Pending implementation and verification.
