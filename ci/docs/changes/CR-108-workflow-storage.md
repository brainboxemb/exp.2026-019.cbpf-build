---
kind: change_request
component: snapshot-content
purpose: Keep a workflow's original run, exit code and files together.
id: CR-108
title: Workflow output and storage objects
status: in-progress
requirements: [hosted-publication-01, hosted-publication-02, hosted-publication-08]
---

# CR 108 — Workflow output and storage objects

## Plan

- WorkflowOutput constructs its stored record from one workflow's original run, actual exit code and file inventory. Move replacement checks and copying into that object. WorkflowStorage stages one build branch update; remove the old internal stage_workflow_output function and update its caller.
- Preserve the previous flat-layout migration at the read boundary, stored JSON, ordering, checksum checks and exact Git lease. No extra storage branch or new policy.
- Review test_snapshot_content.py and hosted storage tests. Keep all existing assertions. Extend the real Git workflow test to refuse changed content and parameters when recovering the same attempt, with the original snapshot unchanged.
- Update the existing class diagram and verify full source tests, Ruff, context and exact candidate evidence.

## Report

- Verification pending.
