---
kind: change_request
component: job
purpose: "Explicit workflow and test selection without editing job files."
id: CR-056
title: Explicit workflow selection
status: in-progress
requirements: [sys-14, job-01, job-04, commands-07]
---

# CR 056 — Explicit workflow selection

## Plan

- Retain default and custom job-file modes. For PR and DEV accept workflow names and optional test selectors directly after the source SHA. MAIN verification remains full.
- Validate the selection with one shared parser; resolve actual native workflow files in the exact checkout. Pass the selection through the existing dispatch as a data input and through the local job CLI. No new scheduler or generated request file.
- Supply existing test roots as defaults; restrict test selectors to the corresponding root and reject option strings, duplicates, unknown parameters or missing native files.
- Keep build and context storage unchanged. Record the explicit selection, effective parameters and request hash in job evidence. No implicit Pages or package work.
- Review job adapter, remote request/dispatch, workflow definitions, native record validation and documentation index tests. Execute full pytest and Behave; add selection, rejection, evidence and dispatch tests. Verify a live explicit subset plus context and HTML generation on DEV after reviewed activation.

## Progress

- Baseline DEV `882253963723bc00136f2a5e560122e60c3a1548`: [51290690095](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51290690095) passed 325 pytest tests and 4 Behave scenarios, with verified build storage. Standard DEV selects only source tests.
- Requirements and architecture updated before implementation.

## Report

Pending implementation and verification.
