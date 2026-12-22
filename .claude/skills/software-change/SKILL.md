---
name: software-change
description: Implement a behavior change, defect fix or refactoring and verify it. Use for executable code changes, not documentation-only changes or adding tests alone.
metadata:
  author: brainboxemb
  version: "0.3.0"
  source: brainboxemb/exp.2026-020.python-project
  adapted_from: af2b4eeaafe7498704d696663a3059dffdf6c84c
---

# Software change

Provisional: not yet evaluated on real agent runs.

Commands and branch policy: CLAUDE.md. Documentation: docs/documentation-spec.md. Resolve product-relative paths using CLAUDE.md.

1. Decide CR need (spec §7). Find the level where behavior changes and its requirement. Use module paths or git grep; repo_map.py is not implemented. Find callers, re-exports, fixtures and indirect uses. Uncertain impact: full suite. Cross-module or API changes: write-architecture.
2. CR: copy assets/change-request.md to the owning product's docs/changes/CR-<next>-<name>.md. Fill Plan, including tests to review, execute and may change with reasons. Record baseline SHA and actual results or unavailable evidence. Follow CLAUDE.md approval policy; freeze Plan and record deviations in Progress.
3. Change affected documents first: write-requirements, then write-architecture. Make the smallest code change. Preserve public API unless authorized. Add only meaningful regression, boundary or new-behavior tests via write-test. Never change expectations for an unchanged contract. Record milestones and surprises only.
4. Verify focused test, full suite and configured checks in CLAUDE.md, or exact hosted CI. For a defect reproduce before fixing when possible. Do not skip, remove or loosen checks.
5. Record exact revision, commands/results, changed tests, deviations and risks. Remove finished exception labels (spec §6); mark CR done only after verification. Follow branch policy. On resume read Plan and last five Progress lines.
