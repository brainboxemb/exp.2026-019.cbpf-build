---
kind: change_request
component: snapshot-content
purpose: Apply a checked build and its bounded log history through local file objects.
id: CR-110
title: Build snapshot and log history
status: done
requirements: [hosted-publication-01, hosted-publication-02, hosted-publication-04, hosted-publication-07, hosted-publication-08]
---

# CR 110 — Build snapshot and log history

## Plan

- BuildSnapshot holds one source directory and original record. Pass its apply method directly to the Git snapshot writer instead of a closure around apply_build_output. Compute old/new order once. Remove that internal function and retain the existing checks and stored JSON.
- BuildLogHistory stages the previous logs and the incoming log, keeping the ten newest original attempts. Remove retain_build_logs and keep the original log names and content comparison. Do not change Git ref handling.
- Review test_snapshot_content.py, hosted storage and Git snapshot tests. Update the internal test call sites to the object method without changing existing assertions. Extend the real Git test to reject modified log content for the same attempt. Verify lint, pytest, Behave, context and the exact candidate.

## Report

- [Final PR run 52075693451](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52075693451) passed 652 tests, Ruff, context and build/output checks after formatting the shortened test call sites. [PR #139](https://github.com/brainboxemb/exp.2026-019.cbpf-build/pull/139) merged DEV `4197c500`. [Integrated DEV run 52075884084](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52075884084) passed all 652 tests and checks with activated commands `610916a1`.
