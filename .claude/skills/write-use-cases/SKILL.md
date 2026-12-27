---
name: write-use-cases
description: Add or change use cases in docs/use-cases/ucNN-name.yml. Describe the actor's interaction with the system and relevant alternative outcomes, not implementation details or test procedures.
---

# Write use cases

Use the owning product paths in CLAUDE.md and documentation-spec.md sections 2–6. Read its index and relevant use-case group.

## Describe the user's goal

- Identify the actor, triggering situation, goal and observable result. A use case explains how the actor uses the software, not what a developer must implement or how a test is coded.
- Describe the usual interaction in a few clear steps. Include relevant alternative outcomes, such as a missing or invalid input, rejected authorization or a failure to complete. Include important starting conditions where the actor needs them.
- Combine variants of the same goal. Do not split every command option into a separate use case or copy all requirements into steps. Name a real command when it helps the reader understand usage, but keep internal algorithms and module design out.
- Check actual support. Do not claim a capability exists because an interface name or requirement is present. Use the specification's exception labels for unfinished functionality.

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

Use one functional group per uc<group>-<name>.yml. Match ID prefix to filename and preserve existing IDs. Group fields: group, use_cases, optional description. Case fields: id, title, actor, steps, optional alternatives and status. Follow the specification for exception labels.

## Verify

- Check that the steps can be followed by the named actor and the result is observable. Review related requirements for missing or contradictory behavior.
- Run existing context generation to validate IDs and links. Review actual integration scenarios before claiming coverage. A valid YAML document does not establish that the use case works.
