---
kind: change_request
component: snapshot-content
purpose: Keep a workflow's original run, exit code and files together.
id: CR-108
title: Workflow output and storage objects
status: done
requirements: [hosted-publication-01, hosted-publication-02, hosted-publication-08]
---

# CR 108 — Workflow output and storage objects

## Plan

- WorkflowOutput constructs its stored record from one workflow's original run, actual exit code and file inventory. Move replacement checks and copying into that object. WorkflowStorage stages one build branch update; remove the old internal stage_workflow_output function and update its caller.
- Preserve the previous flat-layout migration at the read boundary, stored JSON, ordering, checksum checks and exact Git lease. No extra storage branch or new policy.
- Review test_snapshot_content.py and hosted storage tests. Keep all existing assertions. Extend the real Git workflow test to refuse changed content and parameters when recovering the same attempt, with the original snapshot unchanged.
- Update the existing class diagram and verify full source tests, Ruff, context and exact candidate evidence.

## Report

- [Run 52074742024](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52074742024), source `ae279cbf`: 652 tests, Ruff, context and build/output checks passed on the first attempt. [PR #137](https://github.com/brainboxemb/exp.2026-019.cbpf-build/pull/137) merged DEV `f2762eb7`. Real Git tests reject modified files and parameters for an already stored attempt and preserve the original ref.
