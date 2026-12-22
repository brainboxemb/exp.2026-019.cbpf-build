# Architecture

## Purpose and scope

EXP 019 is an experiment for a small, repository-local Python build tool. It builds itself and a separate example library with native Python tools, selects necessary work, records evidence and prepares verified outputs for reuse. The six software/site task identities are deliberately fixed; the context generator is independent. See [implementation status](architecture-status.md) for what exists.

Design goals: a readable repository, one local/hosted execution path, minimal checkout and preparation, reproducible requests, observable failures, and explicit separation of read-only builds from remote writes. No external scheduler, workflow DSL, or implicit build during publication.

## Repository layout

| Location | Ownership |
| --- | --- |
| `.github/workflows/` | GitHub triggers, checkout, runner setup, artifact transport and scoped permissions |
| `build.yml` | Permanent repository build policy, named targets and event defaults |
| `job.yml` | Reserved future root file: concrete work request for a PR |
| `pyproject.toml`, `src/`, `tests/` | Independently packaged example library |
| `ci/pyproject.toml`, `ci/ci_tools/` | Independently packaged Python build tooling; flat setuptools layout |
| `ci/tests/`, `ci/features/` | Test suites of the tooling, grouped by responsibility; executable user scenarios |
| `docs/` | Current architecture, operations, storage, verification and source-owned API reference |
| `docs/history/` | Retained earlier design and observed experiment results, not current requirements |
| `build/` | Ignored generated output, separated by invocation |

The root `build.yml` owns permanent build policy; `.github/workflows/ci.yml` owns hosted execution. Do not copy the existing CBPF or catalog configuration schema into this experiment without a reviewed migration.

## Modules

```mermaid
flowchart TD
    W[GitHub CI or local CLI] --> C[cli]
    C --> A[adapters.targets / changes]
    A --> P[planning: configuration and selection]
    P --> M[model: request and plan]
    C --> E[execution.executor]
    M --> E
    E --> T[TaskRunner protocol]
    T -. implemented by .-> N[adapters.process]
    C --> J[adapters.project: native command vectors]
    J --> N
    E --> R[reporting: recorder]
    R --> O[Run evidence]
    O --> H[Trusted MAIN publication]
    H --> S[Snapshot adapters]
```

| Package | Responsibility | Main entry points |
| --- | --- | --- |
| `model` | Shared task identities, requests, plans and results | `Task`, `BuildRequest`, `BuildPlan`, `TaskResult`, `BuildResult` |
| `planning` | Validate policy, select work, compute cleanup and publication decisions without I/O | `targets.load/select`, `planner.plan`, `policy` |
| `execution` | Run dependency-ready selected tasks; injectable native process boundary | `execute`, `TaskRunner` |
| `adapters` | Git, GitHub, native subprocesses, project commands, staging and storage | `resolve`, `SubprocessRunner`, `process_run`, `update_snapshot` |
| `reporting` | Per-attempt output, timestamps, inventories, test summaries and partitioning | `RunRecorder`, `report`, `write_manifest`, `partition` |
| `commands` | Owner-only remote request parsing, authorization and dispatch | `parse`, `authorize`, `handle` |
| `cli` | Composition root: resolve, prepare, execute and record | `main`, `build_main` |

## Dependency rules

Planning selects tasks and policy without repository I/O. Adapters perform Git, GitHub and process I/O; planning must not depend on adapters. Execution uses the TaskRunner boundary. The CLI composes these responsibilities. Neither library runtime nor planning may depend on the CI runner or generated site. Privileged publication executes trusted MAIN only.

## Public API

The library public export is `src/demo_library/__init__.py`. Tool invocation contracts are the documented `python -m ci` commands and the existing owner command grammar; preserve them unless explicitly changed by a CR. Source docstrings own detailed Python API descriptions.

## Invariants

- Exact source revision, run identity and artifact checksum must agree before publication.
- A context-only request never builds wheels or HTML; authored documentation stays in root docs/.
- Each run-attempt ref contains its own compact record and does not mutate another run.
- Source branches are not generated snapshots; never rewrite them by force.
- An unselected task or missing result is not a successful test.

## Object model

```mermaid
classDiagram
    class BuildRequest {
        scope
        changed_paths
    }
    class Configuration {
        defaults
        targets
    }
    class Target {
        build
        documentation
        publish
        environment
    }
    class BuildPlan {
        tasks
    }
    class TaskRunner {
        <<interface>>
        run(task, log) int
    }
    class SubprocessRunner
    class BuildResult {
        tasks
        passed
    }
    class TaskResult {
        task
        status
        duration_s
        exit_code
        reason
    }
    class RunRecorder
    Configuration "1" o-- "*" Target
    BuildRequest ..> BuildPlan : planner
    Target ..> BuildPlan : selection
    TaskRunner <|.. SubprocessRunner
    BuildPlan ..> TaskRunner : executor
    BuildResult "1" *-- "*" TaskResult
    RunRecorder ..> BuildRequest
    RunRecorder ..> BuildPlan
    RunRecorder ..> BuildResult
```

A request describes desired work; a plan contains selected task identities; results describe what actually happened. These objects do not own external processes. `TaskRunner` supplies the process boundary, allowing the same executor to run native tools or test stubs. The recorder owns the invocation directory, not selection policy.

## Selection

### DES_TARGET_SELECTION

The selection design satisfies [REQ_TARGET_CONFIGURATION](requirements.md#req_target_configuration), [REQ_TARGET_SELECTION](requirements.md#req_target_selection) and [REQ_TARGET_RESOLUTION](requirements.md#req_target_resolution). `planning.targets` owns validation and pure task selection; `adapters.targets` reads the configuration and verified Git comparison and delegates the decision. The adapter depends on planning, not the reverse. The candidate must not weaken its own required verification. This boundary allows policy tests without running build tools.


`build.yml` contains `defaults` (event to named target) and `targets` (build, documentation and publish policy plus optional environment). YAML is parsed safely, rejects duplicate and unknown fields and validates publication constraints. The normal PR default comes from the verified base configuration, not from an unverified candidate change.

| Event or explicit request | Work |
| --- | --- |
| DEV PR, library source or test change | Library build and tests |
| DEV PR, authored site change | Documentation |
| DEV PR, CI implementation or unknown path | Both software packages; site only if selected by documentation policy |
| DEV PR, unchanged policy and only repository README | Empty plan |
| DEV PR, changed/missing base policy or invalid comparison | Full verification, no publication |
| DEV/MAIN push; promotion PR | Full verification; promotion never publishes |
| Explicit `ci`, `library`, `docs`, `context` | Named independent subset |

A shallow PR checkout of depth two contains the candidate and its parents. Verify exact parent identities before comparing paths; use a NUL-delimited native Git diff. Integrated checkout needs only depth one. A missing comparison never proves there are no changes. The legacy `--scope changed` interface still selects docs when library source changes; named target `pr` intentionally selects docs only for authored site changes or a full fallback.

## Execution

```mermaid
flowchart TD
    A[CI wheel] --> B[CI pytest]
    A --> C[CI Behave]
    B --> D[Library wheel]
    C --> D
    D --> E[Library pytest]
    B --> F[Documentation]
    C --> F
    E --> F
```

The graph applies only to tasks in the selected plan. Independent ready tasks can overlap; failed selected prerequisites block their dependents. Dependencies outside a plan do not get silently added. Native tool setup occurs after selection, and a documentation-only or empty plan avoids unnecessary software setup. An empty plan is a recorded skip, not passing library tests.

## Engineering context

The independent `context` command uses `reporting.context` to scan the actual Git working tree without importing project code. It generates YAML per-directory catalogs and per-file records from source-owned docstrings and Markdown, with explicit forward/reverse relationships and requirement-ID lookup where declared. Test filename matches are candidates only. The output is ignored, regenerated rather than maintained by hand, and independent of the six selected build tasks. A source change that cannot be parsed leaves the previous valid index in place. The integrated CI retains this tree as an independent context artifact. Original Markdown is not copied. The explicit context target runs only the generator and retains context and run evidence; it does not select software or HTML tasks. Trusted MAIN writes parentless `doc/main` and `doc/dev` snapshots; HTML remains in the existing website path. Each CI attempt publishes one independent `runs/<run-id>-<attempt>` ref; it never appends to a shared run tree. The authored documentation belongs only in source `docs/`. See [operations](operations.md#local-engineering-context) for the read path and [verification](verification.md) for the checks.

## Hosted boundary

`.github/workflows/ci.yml` is read-only. It executes the candidate, retains per-attempt artifacts and exposes the stable required check name. The separate `commands.yml` runs owner-authorized operations on trusted MAIN. The trusted `publication.yml` workflow on MAIN validates native producer identity and retained bytes before writing generated refs. The storage job and native website deployment are separate outcomes. The actual hosted verification evidence is recorded in the results history. See [storage](storage.md) for the actual publication contract.

## Decisions

- Keep Python selection and execution as the single local/hosted path, with GitHub responsible for events and runner permissions; see [target design](history/target-publication-design.md).
- Keep navigation separate from HTML; see [CR 041](history/independent-context-design.md).
- Use root source docs and independent run-attempt storage; see [CR 042](history/042-storage-and-docs.md).
- If a PR-specific `job.yml` is introduced, it must select actual work rather than duplicate permanent policy. Its contract requires a separate CR.
