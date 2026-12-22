---
kind: architecture
component: execution
purpose: "Explicit job execution and separate merge operations using Woodpecker."
---

# Explicit jobs

## Purpose

Replace project-specific build selection and execution with the native Woodpecker CLI proved in [EXP-021](https://github.com/brainboxemb/exp.2026-021.woodpecker-ci). The CI tool continues to own repository operations and evidence, not the build engine.

## Rules

- Root `job.yml` is the concrete request: a nonempty list of workflow names and a mapping of non-secret string parameters.
- Root `.woodpecker/<name>.yml` files own commands, step dependencies and tool installation. No replacement custom build.yml, task enum, scheduler or affected-file selection for jobs.
- `python -m ci job` reads the request, checks names and supplies native CLI arguments. Use the existing checkout and the local backend; native workflows skip cloning.
- Reserve JOB_OUTPUT for the fresh per-run evidence directory. Native workflows write outputs there; do not interpolate untrusted strings into shell commands. Parameters are ordinary values, not executable shell text.
- The standalone CLI executes multiple workflows sequentially; use native steps for parallel work. No custom parallel scheduler.
- PR request: an owner asks for an exact open same-repository PR head, not an implicit synthetic merge candidate. Report PR identity and actual tested revision. Refuse a changed head before dispatch and a different checkout.
- Merge: separate owner command, expected head and existing route/merge method, native branch protection. No automatic DEV verification or build after the merge.
- DEV job: explicit owner request for the exact integrated DEV revision. No automatic DEV push or PR build after cutover.
- MAIN promotion and existing publication/release contracts are separate. Do not weaken existing MAIN rules or publish partial test outputs as complete products.

## How modules work together

```mermaid
flowchart TD
    A[Owner request] --> B[Stable MAIN listener and active commands ref]
    B --> C[Read-only CI at exact requested revision]
    C --> D[job.yml]
    E[.woodpecker native workflows] --> F[Job adapter]
    D --> F
    F --> G[Woodpecker CLI]
    G --> H[Native reports and files]
    H --> I[Existing artifact retention]
    B --> J[Separate guarded merge]
```

Record aggregate invocation timing and exit code, logs, native JUnit files and requested workflow names. Keep the existing artifact groups; during migration the new job evidence is separate from the legacy run.json schema, so it cannot be mistaken for a full publishable build.

## Decisions

- Native workflows replace the old Python build definitions, not the repository maintenance and publication tooling.
- Migration [partial CR-048]: first verify the adapter and explicit commands while the existing CI path is still available for the migration candidate. Activate the dispatcher independently as specified in [Commands](commands.md), and switch off automatic DEV triggers and obsolete build-selection paths. No new competing public execution model.
