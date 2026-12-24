---
name: write-architecture
description: Create or change the architecture (docs/architecture.md, docs/architecture/<topic>.md) or a module design (docs/design/<module>.md), or check code against them. Use when asked to design or change the architecture or a module's internals, when a code change touches several modules or the public API, or before assuming a documented part exists. Do not use for requirements (use write-requirements).
---

# Write architecture

Levels, paths, status labels and when to split: `docs/documentation-spec.md` sections 2, 3, 6 and 9.

## 1. When to read what
- Change touches several modules or the public API: read `docs/architecture.md`. New code must follow it.
- Cross-module subject: read the matching `docs/architecture/<topic>.md` only.
- Change inside one module: read `docs/design/<module>.md` if it exists.
- Before assuming a part exists: find its label with `grep -rn "\[not-built\|\[partial\|\[deviates" docs/` and `grep -rn "status:" docs/requirements/`.
- Otherwise read none of them.

## 2. Code and document disagree
1. No `deviates` label: change neither. Write the conflict in Progress of the CR and ask the user: fix the code, or change the document.
2. `deviates` label present: continue, but do not widen the deviation.
3. Architecture changes only through a CR. Record the choice in the Decisions section of the document it concerns: choice, rejected alternative, reason.

## 3. Write `docs/architecture.md`
Sections, in this order:
- **Modules**: one sentence per module.
- **Dependency rules**: checkable statements, for example "`parser` does not import `utils`".
- **Public API**: where it is defined and what must stay stable.
- **Invariants**: rules that must never break.
- **Decisions**: one line each.
- **Topics**: one line and a link per `docs/architecture/<topic>.md`.

State what must be true. Do not describe the current code. Do not write "maybe" or "later". New project: write this file first and label every module `[not-built]`.

## 4. Write a topic document
`docs/architecture/<topic>.md` for a subject that crosses modules. Sections: Purpose (one paragraph), Rules (checkable list), How modules work together, Decisions.
When `architecture.md` grows past the limit in spec section 9, move a topic here. Keep in `architecture.md`: module list, dependency rules, public API, invariants and a link.

## 5. Write a module design
`docs/design/<module>.md`, only when the internals need explanation. Sections: Responsibility, Structure (main classes and functions), Algorithms and data structures, Decisions. It must not contradict `architecture.md` or the module's requirements.

## 6. Check
1. Each module in `architecture.md` has a file in `src/<pkg>/`, or the label `[not-built]`.
2. Each dependency rule holds: `grep -n "^from\|^import" src/<pkg>/<module>.py`.
3. Existing module requirements in `docs/design/` refer to their system requirement or architecture rule. Do not invent module requirements to fill a link.
4. Each link points to a file that exists.
5. A finished item has no label left (spec section 6).
