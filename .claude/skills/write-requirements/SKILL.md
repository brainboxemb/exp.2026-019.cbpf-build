---
name: write-requirements
description: Add, change or remove a system requirement or module requirement in system requirement groups or component design YAML. Use when asked to specify behavior, add a requirement, or link a requirement to its parent. Do not use for architecture or module design (use write-architecture).
---

# Write requirements

Levels, paths, ids, links and status labels: `docs/documentation-spec.md` sections 2, 3, 4, 5 and 6.

## 1. Which file?
1. Behavior seen from outside the system: the relevant numbered `docs/requirements/sys<group>-<name>.yml` group, linked from the product index.
2. Behavior of one module, derived from a system requirement or an architecture rule: `docs/design/<module>.yml`. Create the file only when the module has none and its system requirements are too coarse.
3. Search first: `grep -rn "<topic>" docs/requirements/ docs/design/`. System requirements and component requirements have separate locations. If a requirement on the topic exists, change it. Do not add a duplicate.

## 2. Format
```yaml
# docs/design/<module>.yml
component: <module>          # module file only
requirements:
  - id: <module>-<nn>
    text: <one testable sentence>
    parent: sys06-02         # one or more relevant system requirement IDs, or architecture with a note
    status: not-built        # only when not built (spec section 6)
    cr: CR-<nr>              # optional
    note: <optional>
```
For a system group, replace `component` with `group` (title) and `description`, use `sys<group>-<nn>` IDs matching the filename (e.g. `sys06-02`) and link the relevant use-case ID(s) via `parent`. Keep one definition per ID. Only the shown requirement fields are allowed. `id` and `text` are required; module requirements require `parent`.

## 3. Write the text
- One independently testable obligation per ID. Prefer short sentences in plain English. State the actor, action, result and condition where needed.
- Define unfamiliar domain terms in the product index before using them. Prefer explicit names over words such as target, context or stale. Use measurable limits (e.g. retention days) when the contract specifies them.
- Check the current implementation for triggers, failure conditions and time limits. Link to the actual use case; do not invent behavior or coverage.
- Keep implementation mechanisms in design. User-facing command and configuration file names may be requirements when they are part of the interface.
- Put the text in quotes if it contains a colon followed by a space.

## 4. Add, change, remove
- Add: use the next unused number within the system group or module file (spec section 4). When moving between system groups, update the ID and every current reference. A requirement that is not built yet gets `status: not-built`.
- Change behavior: change the text, and in the same change the tests whose docstring names the id.
- Remove: delete the entry. Never reuse the id. Remove `Implements <id>.` lines and tests that name it, or point them to another requirement.

## 5. Check
1. The file loads: `python -c "import sys, yaml; yaml.safe_load(open(sys.argv[1]))" PATH_TO_REQUIREMENTS`.
2. The id is unique: `grep -rn "<id>" src tests docs`. Code and tests name it, unless it is `not-built`.
3. Every module requirement has a `parent` naming one or more existing system requirements, or `architecture` with a note.
