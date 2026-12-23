---
kind: architecture
component: ci
purpose: "Module responsibilities, dependencies and interfaces."
---

# CI tool architecture

The CI tool executes explicitly requested jobs, manages repository operations and publishes verified output.

## Modules

Paths are relative to ci/ci_tools/.

| Module or package | Responsibility |
| --- | --- |
| cli.py | Dispatch the requested operation. |
| adapters/job.py | Read the selected job file and invoke Woodpecker. |
| adapters/ | Perform Git, GitHub, process and file operations. |
| planning/ | Decide merge, cleanup and publication rules without I/O. |
| reporting/ | Record results and generate the navigation index. |
| commands/ | Authorize and dispatch owner commands. |

## Dependency rules

- The CLI connects the modules.
- Planning does not call Git, GitHub or external processes.
- Adapters use planning rules and native tools.
- Woodpecker owns build execution and step dependencies.
- The consumer library does not import the CI tool.

## Public API

See [API](api.yml) for interfaces and [Operations](operations.md) for commands.

## Invariants

- Execute only the work selected in the job file.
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
- [System requirements](requirements/system.yml): required behavior.
