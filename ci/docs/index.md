---
kind: index
component: ci
purpose: "Where to find the CI tool requirements, architecture and commands."
---

# CI tool documentation

This tool selects, runs and verifies Python builds. It also publishes their results.

- Use cases by functional group:
    - [UCG-01 — CI tool development and testing](use-cases/ci-tool-development.yml): develop, test and measure the CI tool itself.
- [System requirements](requirements/system.yml): what the tool must do. Module requirements are in the same directory.
- [Architecture](architecture.md): which modules do the work and how they fit together.
- [API](api.yml): command and Python interfaces.
- [Operations](operations.md): exact commands for working with the tool, testing it and publishing output.

The API file lists the main interfaces; source docstrings define individual functions. Tests own concrete test cases and expected results. Change requests explain individual changes; they are not current rules. The shared documentation specification is at repository root in `docs/documentation-spec.md`.
