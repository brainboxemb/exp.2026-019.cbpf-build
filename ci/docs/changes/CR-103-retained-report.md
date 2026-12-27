---
kind: change_request
component: evidence
purpose: Read retained reports through one object and share MAIN qualification checks.
id: CR-103
title: Retained report model
status: done
requirements: [hosted-publication-04, hosted-publication-05, hosted-publication-08, job-01]
---

# CR 103 — Retained report model

## Plan

- Replace the three-value read_evidence return and separate verify_manifest function with RetainedReport. It owns the source directory, report name and original data; metadata and manifest checks belong to that report. Migrate all internal consumers and direct tests rather than keeping obsolete wrappers.
- Use one is_main_job property for the native MAIN qualification shared by Pages and release staging. Move the current JobDefinition to a dependency-free module so readers can use its MAIN value without importing YAML. Retain the two actual historical MAIN filenames only at this read boundary; do not extend the allowed executable files or loosen qualification.
- Preserve stored JSON, historical artifact formats, hash checks, existing failure behavior and all public CLI entry points. Review every existing evidence consumer and direct validation tests. Update the direct manifest tests for the object API without changing assertions. Add successful and invalid MAIN report cases. Verify Ruff, pytest, Behave, context and exact candidate evidence.

## Report

- [Final run 52071343989](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52071343989), source `c5c3c7a0`: 647 tests, Ruff, context and build/output checks passed. [PR #132](https://github.com/brainboxemb/exp.2026-019.cbpf-build/pull/132) merged DEV `e81b4ed5`. Initial run required formatting in two files. All direct manifest assertions retained.
