---
name: write-requirements
description: Add, change or remove a system requirement or module requirement in system requirement groups or component design YAML. Use when asked to specify behavior, add a requirement, or link a requirement to its parent. Do not use for architecture or module design (use write-architecture).
---

# Write requirements

Use the owning product paths in CLAUDE.md and documentation-spec.md sections 2–6. For CI, requirements are under ci/docs/requirements/ and ci/docs/design/.

## Define behavior

1. Read the relevant use case and existing requirements. Search the owning product for the obligation before adding a new ID. Change an existing requirement rather than creating a second version.
2. Write system requirements for observable behavior and module requirements only where a system requirement is too coarse. Keep architecture and implementation decisions in design unless an interface or mechanism is itself required.
3. State the actual condition, input, required action and observable result, including relevant failure or boundary behavior. Use measurable limits only when the user or contract specifies them. Avoid vague quality terms or invented acceptance criteria.
4. Distinguish required behavior from current implementation. A defect does not justify changing the requirement. Mark unimplemented behavior with the existing exception labels.

## Format

```yaml
component: example
requirements:
  - id: example-01
    text: Reject a request with an empty source name without starting a job.
    parent: sys01-01
```

This is an illustrative format, not a new requirement. For system groups use group, description, sys<group>-<nn> IDs and use-case parents. For modules use component, <module>-<nn> IDs and existing system parents (or architecture with a section note). Follow the specification for optional status, cr and note. Preserve IDs and use the next unused number.

## Change and check

- Review affected callers, design, tests and failure cases when behavior changes. Update tests only where their asserted contract or test quality requires it.
- On removal, delete or update obsolete links; retain a test if it still checks valid behavior. Do not automatically delete tests solely because their requirement ID changed or disappeared.
- Run the existing context generator to validate definitions, unique IDs and typed links. Check the actual implementation and test assertions before declaring coverage. Missing links do not automatically mean untested behavior.
- For a behavior change, follow software-change and run the relevant tests. Documentation validation alone does not prove a requirement is implemented.
