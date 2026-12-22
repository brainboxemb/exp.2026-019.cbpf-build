---
name: software-change
description: Implement a requested behavior change, defect fix or refactoring and verify it. Use for executable code changes. Do not use for documentation-only changes or adding tests alone.
metadata:
  author: brainboxemb
  version: "0.2.0"
  source: brainboxemb/exp.2026-020.python-project
---

# Software change

Provisional: not yet evaluated on real agent runs.

## Orient
- Use CLAUDE.md for exact commands, paths and branch policy. Read the relevant catalog entry or source header, not the whole tree. Search affected symbols and requirements, including exports, fixtures and indirect callers. Run the full suite if impact is uncertain.
- Cross-module, public API or shared-invariant changes: use write-architecture.

## Plan
- Behavior, API or shared-invariant change: create a CR from `assets/change-request.md` at the location specified by CLAUDE.md. Small corrections without contract changes need only an explanatory commit.
- Before code, state desired behavior, unchanged contracts, affected code, architecture/status row and tests to review, execute and may change with reasons. Record baseline SHA and observed test evidence; if unavailable say so. Freeze Plan; record deviations separately.
- Follow project approval policy. Do not ask again for already authorized work.

## Implement
- Smallest change meeting the plan. Preserve public API unless explicitly changed. Update owning requirement/design and tests in the same PR; use write-document, write-test and document-code.
- Never alter an expectation to obtain green results without a contract change. Record only milestones or unexpected decisions in Progress.

## Verify and deliver
- Run focused checks, then documented full verification and configured lint/type checks, or equivalent hosted CI. For a defect, reproduce before fixing where possible. Do not skip or weaken tests.
- Report actual commands or run IDs, exact revision, changed tests, deviations and risks. Queued or skipped is not success.
- Update affected architecture-status rows; mark CR done only after verification. Follow branch policy. On resume read Plan and last five Progress lines.
