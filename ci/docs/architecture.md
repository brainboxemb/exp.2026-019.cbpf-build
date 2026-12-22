# Architecture

## Purpose and scope

EXP 019 is an experiment for a small, repository-local Python build tool. It builds itself and a separate example library with native Python tools, selects necessary work, records evidence and prepares verified outputs for reuse. The six software/site task identities are deliberately fixed; the context generator is independent. 

Design goals: a readable repository, one local/hosted execution path, minimal checkout and preparation, reproducible requests, observable failures, and explicit separation of read-only builds from remote writes. No external scheduler, workflow DSL, or implicit build during publication.

## Repository layout

| Location | Ownership |
| --- | --- |
| `.github/workflows/` | GitHub triggers, checkout, runner setup, artifact transport and scoped permissions |
| `build.yml` | Permanent repository build policy, named targets and event defaults |
| `job.yml` [not-built] | Reserved future root file: concrete work request for a PR |
| `pyproject.toml`, `src/`, `tests/` | Independently packaged example library |
| `ci/pyproject.toml`, `ci/ci_tools/` | Independently packaged Python build tooling; flat setuptools layout |
| `ci/tests/`, `ci/features/` | Test suites of the tooling, grouped by responsibility; executable user scenarios |
| `docs/` | Example library documentation and shared documentation specification |
| `ci/docs/` | CI-tool requirements, architecture, operations, verification and API reference |
| `ci/docs/changes/` | Change requests and their verification; current rules belong in the owning specification |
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
- A context-only request never builds wheels or HTML; authored documentation stays in its owning product's docs/ directory.
- Each run-attempt ref contains its own compact record and does not mutate another run.
- Source branches are not generated snapshots; never rewrite them by force.
- An unselected task or missing result is not a successful test.

## Build selection and execution

See [build execution](architecture/build-execution.md) for task selection, object model, dependency graph and fallback decisions.

### DES_TARGET_SELECTION

The named target contract lives in [planning-targets.yml](requirements/planning-targets.yml) and [adapters-targets.yml](requirements/adapters-targets.yml). Planning owns pure decisions; adapters verify source identity and perform I/O.

## Topics

### Engineering context

The independent `context` command uses `reporting.context` to scan the actual Git working tree without importing project code. It generates YAML per-directory catalogs and per-file records from source-owned docstrings and Markdown, with explicit forward/reverse relationships and requirement-ID lookup where declared. Test filename matches are candidates only. The output is ignored, regenerated rather than maintained by hand, and independent of the six selected build tasks. A source change that cannot be parsed leaves the previous valid index in place. The integrated CI retains this tree as an independent context artifact. Original Markdown is not copied. The explicit context target runs only the generator and retains context and run evidence; it does not select software or HTML tasks. Trusted MAIN writes parentless `doc/main` and `doc/dev` snapshots; HTML remains in the existing website path. Each CI attempt publishes one independent `runs/<run-id>-<attempt>` ref; it never appends to a shared run tree. [partial CR-042] Trusted MAIN promotion and live verification remain open. The CI tool owns `ci/docs/`; consumer documentation belongs under root `docs/`. See [operations](operations.md#local-engineering-context) for the read path and [verification](verification.md) for the checks.

### Hosted boundary

`.github/workflows/ci.yml` is read-only. It executes the candidate, retains per-attempt artifacts and exposes the stable required check name. The separate `commands.yml` runs owner-authorized operations on trusted MAIN. The trusted `publication.yml` workflow on MAIN validates native producer identity and retained bytes before writing generated refs. The storage job and native website deployment are separate outcomes. Native Pages deployment [partial CR-042]: snapshot storage succeeds independently; live deployment must still be verified. Actual hosted verification evidence belongs in the relevant change review. See [storage](storage.md) for the actual publication contract.

## Decisions

- Keep Python selection and execution as the single local/hosted path, with GitHub responsible for events and runner permissions; see [target design](https://github.com/brainboxemb/exp.2026-019.cbpf-build/blob/b1b01228af94dd54cc85f39aa9889a9823122a60/ci/docs/history/target-publication-design.md).
- Keep navigation separate from HTML; see [CR 041](changes/CR-041-independent-context.md).
- Use independent run-attempt storage; source documentation is separated by product in CR 044; see [CR 042](changes/CR-042-storage-and-docs.md).
- If a PR-specific `job.yml` is introduced, it must select actual work rather than duplicate permanent policy. Its contract requires a separate CR.
- CAD task execution [not-built]: outside current experiment.
