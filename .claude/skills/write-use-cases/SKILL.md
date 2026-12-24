---
name: write-use-cases
description: Add or change use cases in docs/use-cases/ucNN-name.yml. Use for describing what an actor wants to accomplish with the software, not requirements, architecture or test procedures.
---

# Write use cases

Use the owning product's paths in AGENTS.md and the documentation specification (sections 2–6).

## Choose the group
- Read the product's docs/index.md and open only the relevant group file.
- One functional group per file: `uc<group>-<name>.yml`. Aim for at most about ten cases. If needed, create a new group with a new number; preserve existing IDs.
- The group title and description define its scope. Do not mix independent purposes.

## Format

```yaml
group: Interval queries
description: Obtain information about existing intervals, without changing them.
use_cases:
  - id: uc01-01
    title: Determine whether a tick belongs to an interval
    actor: Calling application
    goal: Determine whether a supplied tick belongs to an existing interval.
```

Required group fields: group, description, use_cases. Required case fields: id, title, actor, goal. Optional: status (exception labels in the specification). Use a short goal, not a workflow or a list of rules.

Use the filename prefix in each ID. Never reuse a group or case number; renaming the descriptive filename does not change IDs.

## Write
- Describe one independently useful actor goal and its observable result.
- Combine selections and variants of the same goal. Do not make each variant a separate case.
- Put constraints, failure rules and interface contracts in the linked system requirements; put design in architecture. Do not duplicate them in use cases.
- Check existing behavior. Mark unfinished functionality; do not invent support.

## Check
1. Load the YAML using the existing YAML loader or PyYAML.
2. Check filename/ID agreement, unique IDs and group scope.
3. System requirements link to cases through parent; integration tests may name the case ID on the first docstring line. Report missing coverage rather than inventing links.
