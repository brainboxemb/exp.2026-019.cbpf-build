---
kind: index
component: ci
purpose: "Where to find the CI tool requirements, architecture and commands."
---

# CI tool documentation

This tool executes requested native jobs, manages repository operations and publishes verified outputs.

- Use cases by functional group:
    - [UC01 — Standalone CI tool development](use-cases/uc01-standalone-development.yml): run the CI tool from source and test it locally.
    - [UC02 — CI tool in GitHub context](use-cases/uc02-github-context.yml): run and test the CI tool on GitHub and see the results.
    - [UC03 — Explicit repository operations](use-cases/uc03-manual-flows.yml): run jobs, merge, activate commands, clean up branches, verify MAIN, generate navigation and publish the website.
A workflow is a selectable unit of work, such as a test suite. A job selects workflows and their parameters. A run is one GitHub Actions execution; an attempt is one execution or rerun of that run. A source revision is a Git commit identified by its SHA. Promotion means merging DEV into MAIN, not publishing a release. The automatic promotion check runs on the proposed merge result, not on the PR's source commit; it does not replace stored build or navigation output. The product is the software that uses the CI tool. The navigation index (the `context` workflow) links the original documents, code and tests; it is not the HTML website.

- System requirements by functional group:
    - [SYS01 — Execution](requirements/sys01-execution.yml): Job selection, source verification and execution from source.
    - [SYS02 — Testing](requirements/sys02-testing.yml): Independent local and hosted verification of the CI tool.
    - [SYS03 — Repository operations](requirements/sys03-repository-operations.yml): Explicit merges and branch cleanup.
    - [SYS04 — Commands](requirements/sys04-commands.yml): Owner requests and independent activation of command implementations.
    - [SYS05 — Reporting](requirements/sys05-reporting.yml): Recognizable run titles and observed execution timings.
    - [SYS06 — Storage and publication](requirements/sys06-storage-publication.yml): Build results, direct storage, publication and exact recovery.
    - [SYS07 — Documentation](requirements/sys07-documentation.yml): Original documentation and independent navigation.
- [Component design](design/): module requirements and design documents, grouped by component name.
- [Architecture](architecture.md): which modules do the work and how they fit together.
- [API](api.yml): command and Python interfaces.
- [Operations](operations.md): exact commands for working with the tool, testing it and publishing output.

The API file lists the main interfaces; source docstrings define individual functions. Tests own concrete test cases and expected results. Change requests explain individual changes; they are not current rules. The shared documentation specification is at repository root in `docs/documentation-spec.md`.
