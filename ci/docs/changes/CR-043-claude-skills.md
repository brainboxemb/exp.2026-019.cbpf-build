---
id: CR-043
title: Claude-first engineering skills and architecture status
status: superseded
---

# CR 043 — Claude-first engineering skills and architecture status

> Historical request. See the [original at the previous source revision](https://github.com/brainboxemb/exp.2026-019.cbpf-build/blob/b1b01228af94dd54cc85f39aa9889a9823122a60/ci/docs/history/043-claude-architecture-skills.md). Current rules are in [architecture](../architecture.md) and [system requirements](../requirements/system.yml).

## Plan
- Desired behavior: adopt the supplied Python skills as adapted in EXP-020 CR 015. CLAUDE.md and .claude/skills own instructions; AGENTS.md and .agents/skills redirect. Keep existing project-specific build and documentation commands.
- Unchanged contracts: build selection, remote authorization, source identity, publication and test expectations. No new dependencies, workflows or generated document copies.
- Affected code: no production changes; skill discovery, architecture and documentation checks only.
- Architecture: normative ownership/dependency/API rules in architecture.md; actual implementation and known deviations in architecture-status.md. Separate historical observations from design.
- Tests:
  - Review: documentation/test_documentation.py and context tests, strict MkDocs.
  - Execute: existing complete candidate CI and exact integrated DEV CI.
  - May change: add structural checks for canonical skill links and architecture status; no behavioral expectations changed.
- Verification: use existing CI workflow and exact revision checks; no invented lint or repo-map command.

## Progress
- Baseline DEV b3e6022172b079db6da2ad133c215873fa2dd18a; no local execution claimed. Existing CR 042 candidate passed.

## Report
Record exact run evidence in review, mark done only after verification.
