---
kind: change_request
component: hosted-publication
purpose: "Independent successful context snapshot per open pull request."
id: CR-059
title: Pull request context storage
status: in-progress
requirements: [sys-08, hosted-publication-06, cleanup-01]
---

# CR 059 — Pull request context storage

## Plan

- Derive doc/pr-N from the already verified build/pr-N target. Require successful context and exact trusted PR head evidence. Retain the existing default jobs, artifact groups and separate Pages policy.
- Extend the generated-ref policy and existing explicit cleanup to verified closed PR documentation refs. Keep permanent refs and open PRs; use the existing exact SHA lease.
- Review snapshot, hosted publication, cleanup and generated-branch policy tests. Execute full pytest and Behave; add PR context publication and cleanup tests. Verify a real context-only job for the open change PR before merge.

## Progress

- Baseline DEV `8f9e5d461231f5873584a58388e1e8d220c62957`: [51344856395](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51344856395) passed 354 pytest and 4 Behave; [51345408177](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51345408177) verified integrated DEV context storage. Standard PR does not generate context.

## Report

Pending implementation and verification.
