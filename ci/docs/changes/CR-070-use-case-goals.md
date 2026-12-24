---
kind: change_request
component: ci
purpose: Define actor goals without repeating rules or implementation details.
id: CR-070
title: Concise use cases
status: in-progress
requirements: [context-02, sys-01, sys-02, sys-09, sys-16]
---

# CR 070 — Concise use cases

## Plan

- Describe local and hosted execution and testing as separate actor goals; consolidate test selection variants.
- Consolidate PR and DEV job execution. Describe MAIN promotion as an existing actor goal.
- Retain surviving IDs; redirect references from retired cases. Never reuse their numbers.
- Keep rules in the existing system requirements and design in architecture. Keep cleanup selection automatic but deletion explicit; preview is available and does not change branches.
- Update the existing use-case skill and parser for concise goal records. Preserve readability of older step-based documents.
- Verify navigation links and the existing behavior; do not change runtime merge or cleanup policy.

- Separate system requirement groups into `requirements/system/`; keep component files and their existing source links unchanged. Preserve individual generated requirement records.

## Report

The first candidate [51643942556](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51643942556) passed 453 Pytest tests, four Behave scenarios, Ruff, context and documentation. Verify the final directory layout on the updated candidate.
