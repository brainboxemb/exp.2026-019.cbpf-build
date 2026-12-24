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
- System requirements by functional group:
    - [SYS01 — Execution](requirements/sys01-execution.yml): Job selection, source verification and execution from source.
    - [SYS02 — Testing](requirements/sys02-testing.yml): Independent local and hosted verification of the CI tool.
    - [SYS03 — Repository operations](requirements/sys03-repository-operations.yml): Explicit merges and branch cleanup.
    - [SYS04 — Commands](requirements/sys04-commands.yml): Owner requests and independent activation of command implementations.
    - [SYS05 — Reporting](requirements/sys05-reporting.yml): Recognizable run titles and observed execution timings.
    - [SYS06 — Storage and publication](requirements/sys06-storage-publication.yml): Build results, direct storage, publication and exact recovery.
    - [SYS07 — Documentation](requirements/sys07-documentation.yml): Original documentation and independent navigation.
  Module requirements are in the same directory.
- [Architecture](architecture.md): which modules do the work and how they fit together.
- [API](api.yml): command and Python interfaces.
- [Operations](operations.md): exact commands for working with the tool, testing it and publishing output.

The API file lists the main interfaces; source docstrings define individual functions. Tests own concrete test cases and expected results. Change requests explain individual changes; they are not current rules. The shared documentation specification is at repository root in `docs/documentation-spec.md`.
