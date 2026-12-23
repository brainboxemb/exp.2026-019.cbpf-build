---
kind: change_request
component: context
purpose: "Functional context index instead of source-tree navigation."
id: CR-057
title: Functional context index
status: done
requirements: [sys-03, context-01, context-02, context-03]
---

# CR 057 — Functional context index

## Plan

- Keep authored documentation, source locations, exact revision and existing contract validation. Replace generated tree and contract directories with product-local functional entry points.
- Group modules and tests by declared component; retain original paths, signatures, contract links and distinguish explicit tests from candidates. Keep use-case group and direct requirement ID lookup. Index current architecture as links, not copies; omit historical CRs.
- Validate the new schema in context publication; keep compatibility with retained schema 1 evidence. No changes to CI selection, website or source layout.
- Review context generation, documentation and snapshot tests. Update only output-layout expectations, preserve validation and recovery assertions, add component and schema checks. Run full source suite and verify a context-only DEV job.

## Progress

- Baseline DEV `9e6bc04ed5344c67c64f11bda4e7313f29687686`: [51334793394](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51334793394) succeeded; doc/dev contains 106 source records and 59 contract records. Source layout retained.
- Updated requirements and architecture before implementation.

- First candidate [51339329402](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51339329402): 347 pytest tests and 4 Behave scenarios passed. Added a direct schema-2 publication/replacement regression test and prevented catalog filename collisions.

## Report

- [51339650457](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51339650457): 348 pytest and 4 Behave passed.\n- Merged PR #70 at fea62626636e5c372c7dd83ea20042a0a16e8250. [51340046038](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51340046038) generated and published schema 2 to doc/dev. 121 files, 214109 bytes in the published snapshot. No Pages change.
