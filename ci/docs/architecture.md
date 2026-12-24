---
kind: architecture
component: ci
purpose: "Module responsibilities, dependencies and interfaces."
---

# CI tool architecture

The CI tool executes explicitly requested jobs, manages repository operations and publishes verified output.

## Packages

Paths are relative to ci/ci_tools/. Organize by functional responsibility, not by technical layers. An independent responsibility with several related modules receives its own subpackage; a single module does not need a directory.

| Package | Responsibility |
| --- | --- |
| commands/ | Parse, authorize and dispatch owner commands. |
| execution/ | Select jobs and execute native Woodpecker workflows. |
| repository/ | GitHub communication; merge/ and cleanup/ contain their respective policy and operation. |
| storage/ | Retain and verify build artifacts, evidence and generated refs; evidence.py reads retained evidence; snapshot/ contains Git transport, metadata, build and context snapshots. |
| publication/ | Select, verify and publish retained output; pages/ contains policy, source validation, staging and website snapshot assembly; release/ contains release preparation and staging. |
| documentation/ | Generate the source navigation index and traceability. |
| reporting/ | Record events, render reports and measure timing. |

## Dependency rules

- The CLI dispatches to the responsible functional package.
- Keep pure decisions separate from side effects within each responsibility. For example, repository/cleanup/policy.py does not call Git or GitHub; operation.py applies the decisions.
- Use repository/github.py for GitHub operations and storage/snapshot/ for generated ref updates. Keep source build and trusted publication entry points separate.
- Storage does not import publication. Publication consumes verified storage evidence and uses snapshot transport.
- Woodpecker owns build execution and step dependencies.
- The consumer library does not import the CI tool.

## Public API

See [API](api.yml) for interfaces and [Operations](operations.md) for commands.

## Invariants

- Standard job configuration is in `.ci/`, optional explicit custom jobs are in root `job.pr.yml` and `job.dev.yml`, native workflow files in `.woodpecker/`, and GitHub orchestration in `.github/`. The `ci/` directory owns the CI tool itself.
- Execute only the work selected in the job file or explicit workflow selection.
- Source tests do not require wheels.
- Build jobs have read-only repository access; only reviewed storage, command and Pages jobs may write.
- Commands and publication listeners on MAIN use the fixed, explicitly activated trusted commands ref; never execute producer source with a write token.
- Bind jobs and merges to exact source revisions.
- Verify source identity and file hashes before publishing.

## Decisions

- Use native Woodpecker workflows rather than a Python task scheduler.
- Keep command activation separate from product promotion.
- Store the latest complete available build output per target, with no reachable Git history; keep historical attempts in native artifacts.

## Topics

- [Execution](architecture/execution.md): inputs, execution and evidence.
- [Explicit jobs](architecture/job.md): job file format and request rules.
- [Commands](architecture/commands.md): authorization and activation.
- [Publication](architecture/publication.md): storage and publication.
- [System requirements](index.md#ci-tool-documentation): required behavior.
