---
kind: architecture
component: ci
purpose: "Module responsibilities, dependencies and interfaces."
---

# CI tool architecture

The CI tool has two uses: develop and test the CI tool itself, and build and test a consumer project. Both local execution and GitHub Actions run Python from the checkout. GitHub starts jobs; Python selects tasks.

## Modules

All paths are relative to `ci/ci_tools/`.

| Module or package | Responsibility |
| --- | --- |
| `cli.py` | Read the command, prepare tools and start execution. |
| `model.py` | Define build requests, task plans and results. |
| `planning/` | Select tasks and define publication and cleanup rules. |
| `execution/` | Run tasks in dependency order. |
| `adapters/` | Access Git, GitHub, files and external commands. |
| `reporting/` | Write run records, test reports, manifests and the navigation index. |
| `commands/` | Validate and execute remote CI commands from the owner. |

## Dependency rules

- Planning uses the model. It does not call Git, GitHub or external processes.
- Adapters perform external operations and use planning rules.
- Execution uses the `TaskRunner` interface, so tests can substitute a runner.
- The CLI connects the modules. The example library does not import the CI tool.
- GitHub workflows provide events, runners, credentials and artifact transport.

## Public API

The [API](api.yml) describes the command entry points and Python interfaces. [Operations](operations.md) describes how to use them.

## Invariants

- Running or testing Python source does not require an installed CI wheel.
- Keep test-only work separate from packaging. A test-only target must not create wheels [partial CR-045 for hosted verification].
- Run only selected tasks. Do not silently add prerequisites.
- Block tasks whose selected prerequisites failed.
- Distinguish passed, failed, blocked and missing results.
- CI has read-only repository access. Privileged commands execute the fixed trusted commands ref; publication executes trusted MAIN.
- Never force-push source branches.
- Check the source revision and file hashes before publishing.

## Decisions

- One Python build implementation for local and hosted execution.
- CI source, tests and documentation belong under `ci/`, separate from the example library.
- Keep original documentation with its product. Generate an index instead of copying documents.
- Keep each CI attempt separately from reusable build products.
- Explicit `job.yml` with native Woodpecker definitions [partial CR-048]: see [Explicit jobs](architecture/job.md). The old execution path remains during migration only.
- CAD tasks [not-built]: outside this experiment.

## Topics

- [Execution](architecture/execution.md): existing build selection and results during migration.
- [Explicit jobs](architecture/job.md): native Woodpecker execution, explicit PR/DEV jobs and independent merge.
- [Commands](architecture/commands.md): independent activation and remote command trust boundary.
- [Publication](architecture/publication.md): branches, artifacts, publication rules and recovery.
- [Use-case groups](index.md): user goals and results.
- [System requirements](requirements/system.yml): required behavior.

Module requirements specify the obligations of individual modules from the system requirements and the architecture rules above and in the topic documents.
