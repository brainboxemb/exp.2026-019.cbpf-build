---
kind: architecture
component: ci
purpose: "Which modules do the work and how they fit together."
---

# CI tool architecture

The CI tool builds and tests a Python project locally or on GitHub Actions. Both use the same Python commands. The tool selects the work, runs it, records the result and can publish verified output. It does not own the software it builds.

## Modules

| Module or package | Responsibility |
| --- | --- |
| `cli` | Read the request, prepare tools and start the selected work. |
| `model` | Define build requests, plans and results. |
| `planning` | Validate build.yml, choose tasks and decide what may be published or deleted. |
| `execution` | Run tasks when their selected prerequisites have passed. |
| `adapters` | Call Git, GitHub and native build tools; read and write files and refs. |
| `reporting` | Record results, check file inventories, generate reports and the navigation index. |
| `commands` | Validate and dispatch owner-authorized remote commands. |

```mermaid
flowchart TD
    G[GitHub Actions or local command] --> C[cli]
    C --> A[adapters.targets]
    A --> P[planning]
    P --> M[model]
    C --> E[execution]
    M --> E
    E --> T[TaskRunner]
    T -. implemented by .-> N[adapters.process]
    E --> R[reporting]
    R --> F[Run evidence]
    F --> H[Trusted MAIN publisher]
    H --> S[Generated refs]
```

## Dependency rules

- Planning uses the model and makes decisions without Git, GitHub or subprocess calls. Adapters perform those calls and use planning.
- Execution uses the TaskRunner interface, so tests can substitute a runner without launching build tools.
- The CLI ties the parts together. The consumer library does not import the CI tool.
- GitHub workflows supply events, a checkout, Python, permissions and artifact transport. Python owns the build and publication decisions.

## Public API

The supported entry points are `python -m ci` and the owner-authorized `/ci` commands in [operations](operations.md). Source docstrings describe the Python interfaces. The root `build.yml` defines named targets and event defaults.

## Invariants

- Run only the selected tasks. If a selected prerequisite fails, block its dependants; keep independent results.
- Treat missing, skipped and failed tests differently from passing tests.
- Publish only output whose run, source revision and hashes have been verified.
- Builds are read-only on GitHub. Only trusted MAIN code performs privileged publication and remote commands.
- Never force-push source branches. Generated refs use exact Git leases.
- A context-only request generates the navigation index without building software or HTML.

## Decisions

- Use native Python build tools and one execution path rather than a separate CI language.
- Keep the CI tool independent of the consumer. Its source, documentation and tests live under `ci/`.
- Keep authored documentation in the owning product and generate only a navigation index; do not copy source documents.
- Store each completed CI attempt separately; reuse verified products without rebuilding.
- A per-PR `job.yml` [not-built] requires its own change request. It must not duplicate build.yml or accept arbitrary shell commands. CAD tasks [not-built] are outside this experiment.

## Topics

- [Execution](architecture/execution.md): how a request selects tasks, how tasks run and how the result is recorded.
- [Publication](architecture/publication.md): where output is stored, how a producer is verified and which refs may be written.
- [System requirements](requirements/system.yml): the required behavior. Module requirements are in the same directory.
