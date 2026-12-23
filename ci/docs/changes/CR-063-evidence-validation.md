---
kind: change_request
component: storage
purpose: "Remove duplicated retained-evidence validation without changing publication policy."
id: CR-063
title: Shared evidence validation
status: in-progress
requirements: [sys-02, hosted-publication-04, hosted-publication-06]
---

# CR 063 — Shared evidence validation

## Plan

- Consolidate repeated manifest provenance, report checksum and path validation in the existing storage/evidence.py module. Reuse it from history, context, Pages and native release staging.
- Retain each caller's identity and eligibility conditions, exact source checks, legacy retained evidence support and checksum protections. Do not remove historical MAIN support while MAIN still uses it.
- Simplify repeated manifest inventory traversal and the hosted publication control flow. No new package, dependency, scheduler or public command.
- Review existing publication, snapshot, release, history and manifest tests. Preserve their behavioral assertions; add focused shared-validation regressions. Run full pytest and Behave, context and HTML generation.

## Progress

- Baseline DEV `26d14330dae8eecf59a8a22e1a1e5dbc3338e4f6`: PR #76 standard and custom jobs passed 375 tests and scenarios; see [51418319427](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51418319427) and [51419868140](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51419868140).

## Report

Pending verification.
