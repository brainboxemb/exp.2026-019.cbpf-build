---
kind: change_request
component: ci
purpose: "Keep the agent instructions and skills in one place."
id: CR-043
title: Use CLAUDE.md and Claude skills as the main instructions
status: done
---

# CR 043 — Use CLAUDE.md and Claude skills as the main instructions

## Plan

### Why

The repository maintained instructions for more than one agent. This can lead to different rules for the same task. The project is intended to work primarily with Claude.

### What changes

- Put the repository instructions in `CLAUDE.md`.
- Put the actual skill instructions in `.claude/skills/`.
- Make `AGENTS.md` and `.agents/skills/` point to the Claude instructions instead of maintaining separate procedures.
- Adopt the supplied skills for software changes, architecture, writing documents, tests, source documentation and skill writing.
- At this point, introduce `architecture-status.md` to show what has been built and what is missing.

Keep the existing build commands, permissions, tests and software behavior.

### Tests

Check that both agent entry points lead to the same skills and that skill names and metadata agree. Check the architecture status file and run the existing full CI and strict documentation build.

## Progress

Implemented and merged through [PR #43](https://github.com/brainboxemb/exp.2026-019.cbpf-build/pull/43).

## Report

- Candidate CI [51008677167](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51008677167) passed.
- DEV CI [51008826627](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51008826627) passed.
- The skills were not evaluated in actual Claude sessions. No improvement in agent efficiency was established.

Later change: [CR 044](CR-044-documentation-spec.md) removes the architecture status file and replaces the old skill set. CLAUDE.md remains the main instruction file.

[Original request](https://github.com/brainboxemb/exp.2026-019.cbpf-build/blob/7ea54462389ce3306c74851a8bb3c7db8f89f1a9/ci/docs/changes/CR-043-claude-skills.md)
