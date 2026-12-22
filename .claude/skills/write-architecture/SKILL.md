---
name: write-architecture
description: Design or change the architecture and implementation status, or check code against them. Use for cross-module or public API changes. Do not use for one feature requirement.
metadata:
  author: brainboxemb
  version: "0.2.0"
  source: brainboxemb/exp.2026-020.python-project
---

# Write architecture

Provisional: not yet evaluated on real agent runs.

- `docs/architecture.md`: how the system must be. Write before code; change only by deliberate decision.
- `docs/architecture-status.md`: what is built. Code is the truth about implementation. No third current-state document.

## Read and decide
- Cross-module, public API or shared-invariant change: read architecture and affected status rows. For an internal correction within existing boundaries, neither is required.
- Before assuming a component exists, read its status.
- Unrecorded conflict: record it in CR Progress and ask whether to correct code or design, unless already explicitly decided. Known deviation: do not widen it.
- Change architecture only through a CR; record the reason and rejected alternatives in the owning design, not a duplicate document.

## Write architecture
Use Modules, Dependency rules, Public API, Invariants and Decisions. State checkable rules, stable interfaces and ownership, not implementation progress. Retain the native design IDs and links used by the project.

## Update status
One row per component or dependency rule. Use Component | Status | CR | Remark.
- not-built: absent
- partial: incomplete; name what is missing
- built: exists and conforms
- deviates: known mismatch; state it explicitly

Update affected rows in the same PR; add/remove rows with their architectural component. Check built rows against actual source and relevant tests. Use the documented commands in CLAUDE.md; do not invent a mapping script.
