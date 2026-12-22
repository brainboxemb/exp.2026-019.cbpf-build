---
name: write-architecture
description: Create or change architecture, cross-module topics or module design, or check code against them. Do not use for requirements.
metadata:
  author: brainboxemb
  version: "0.3.0"
  source: brainboxemb/exp.2026-020.python-project
  adapted_from: af2b4eeaafe7498704d696663a3059dffdf6c84c
---

# Write architecture

Provisional: not yet evaluated on real agent runs.

Levels, paths, labels, splitting: docs/documentation-spec.md §§2,3,6,9. Resolve docs/ paths relative to the owning product using CLAUDE.md.
- Multi-module/public API change: read architecture.md. Cross-module subject: read linked architecture/<topic>.md. Internal change: read design/<module>.md if it exists. Before assuming a documented part exists, check inline exception labels and requirement status.
- Conflict without deviates label: change neither; record conflict in CR Progress and ask unless explicitly resolved. Known deviation: do not widen it. Architecture changes require a CR; record decision and rejected alternative.
- Architecture sections in order: Modules, Dependency rules, Public API, Invariants, Decisions, Topics. State checkable desired rules, not a current-state narrative. Label unfinished items in place; no status file.
- Topic: Purpose, Rules, How modules work together, Decisions. Module design only when needed: Responsibility, Structure, Algorithms and data structures, Decisions.
- Check module paths or not-built labels, import rules, system parent links, document links and removed finished labels. Use existing checks in CLAUDE.md.
