---
kind: change_request
component: hosted-publication
purpose: "Independent successful context snapshot per open pull request."
id: CR-059
title: Pull request context storage
status: done
requirements: [sys-08, hosted-publication-06, cleanup-01]
---

# CR 059 — Pull request context storage

## Plan

- Derive doc/pr-N from the already verified build/pr-N target. Require successful context and exact trusted PR head evidence. Retain the existing default jobs, artifact groups and separate Pages policy.
- Extend the generated-ref policy and existing explicit cleanup to verified closed PR documentation refs. Keep permanent refs and open PRs; use the existing exact SHA lease.
- Review snapshot, hosted publication, cleanup and generated-branch policy tests. Execute full pytest and Behave; add PR context publication and cleanup tests. Verify a real context-only job for the open change PR before merge.

## Progress

- Baseline DEV `8f9e5d461231f5873584a58388e1e8d220c62957`: [51344856395](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51344856395) passed 354 pytest and 4 Behave; [51345408177](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51345408177) verified integrated DEV context storage. Standard PR does not generate context.

- Candidate qualification succeeded; activated reviewed controller and verified live PR context and HTML generation before merge.
- PR #72 merged to DEV at `df86a6ebcd67f217e467354e234079c8caa45389`. Integrated DEV verification and closed PR cleanup preview succeeded.

## Report

| Verification | Result |
| --- | --- |
| [51353268475](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51353268475) | 363 pytest and 4 Behave passed at `cdcb8a853746c20f8daa1ffc5c58735f5ec9ed35`. |
| [51353608941](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51353608941) | Explicit PR context + docs; 124 context and 88 HTML files. Verified parentless doc/pr-72 at `882a5c9da103d9099262fe8dfe52b30d9a9076b0`; doc/dev unchanged. |
| [51357685641](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51357685641) | Integrated DEV: 363 pytest and 4 Behave passed; verified 124 context and 88 HTML files; doc/dev updated to `6c34f62ce66a3d9d7b0315cc4d798ba05de6b720`. |
| [51357802423](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51357802423) | Cleanup preview classified doc/pr-72 as eligible and kept doc/dev and doc/main. |

Tests cover current successful PR context, failed and context-free jobs, closed PR refusal, generated-ref protection and cleanup eligibility. The live PR check also selected HTML generation rather than context alone. Standard jobs and Pages remain unchanged. Actual deletion uses existing explicit cleanup and the Git lease; the PR snapshot is retained for review. MAIN promotion is independent.
