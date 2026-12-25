---
name: write-use-cases
description: Add or change use cases in docs/use-cases/ucNN-name.yml. Describe the actor's interaction with the system and relevant alternative outcomes, not implementation details or test procedures.
---

# Write use cases

Use the owning product paths in CLAUDE.md and docs/documentation-spec.md (sections 2–6).

## Choose the group
- Read the product's docs/index.md and the relevant group file.
- One functional group per file: uc<group>-<name>.yml. Match the ID prefix to the filename. Preserve established IDs unless an explicit renumbering updates all references.

## Format

```yaml
group: Interval queries
use_cases:
  - id: uc01-01
    title: Find an interval
    actor: Calling application
    steps:
      - The application supplies a tick.
      - The system returns the matching interval.
    alternatives:
      - "No match: return an empty result."
```

Required group fields: group, use_cases. Required case fields: id, title, actor, steps. Optional: alternatives and status (exception labels in the specification). Do not add a separate goal field. A short group description is optional if it clarifies scope.

## Write
- Give the actor's goal in the title.
- Describe the normal interaction in two to four short steps, including the observable result.
- Add relevant failure or alternative outcomes only. Do not copy all linked requirements.
- Combine selections and variants of the same goal. Do not describe internal modules, file formats or implementation mechanisms.
- Check actual behavior. Mark unfinished functionality; do not invent support.

## Check
- Run the context generator or its relevant documentation tests.
- Check unique IDs and filename/ID agreement; keep requirement parents and declared integration tests aligned.
