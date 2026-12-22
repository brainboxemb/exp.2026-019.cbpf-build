---
kind: index
component: ci
purpose: "Where to find the CI tool requirements, architecture and commands."
---

# CI tool documentation

This tool executes requested native jobs, manages repository operations and publishes verified outputs.

- Use cases by functional group:
    - [UC01 — Standalone CI tool development](use-cases/uc01-standalone-development.yml): local source, unit and integration tests.
    - [UC02 — CI tool in GitHub context](use-cases/uc02-github-context.yml): execute and test in GitHub Actions, inspect timings and retrieve independent run records.
    - [UC03 — Explicit repository operations](use-cases/uc03-manual-flows.yml): run a PR job, merge separately, run an integrated DEV job and clean up obsolete branches.
- [System requirements](requirements/system.yml): what the tool must do. Module requirements are in the same directory.
- [Architecture](architecture.md): which modules do the work and how they fit together.
- [API](api.yml): command and Python interfaces.
- [Operations](operations.md): exact commands for working with the tool, testing it and publishing output.

The API file lists the main interfaces; source docstrings define individual functions. Tests own concrete test cases and expected results. Change requests explain individual changes; they are not current rules. The shared documentation specification is at repository root in `docs/documentation-spec.md`.
