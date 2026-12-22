---
kind: architecture
component: execution
purpose: "Explicit job execution and separate merge operations using Woodpecker."
---

# Explicit jobs

## Purpose

A job specifies the work to execute. Woodpecker runs that work; the CI tool records the result.

## Rules

- Root `job.yml` is the concrete request: a nonempty list of workflow names and a mapping of non-secret string parameters.
- Root `.woodpecker/<name>.yml` files own commands, step dependencies and tool installation. No replacement custom build.yml, task enum, scheduler or affected-file selection for jobs.
- `python -m ci job` reads the request, checks names and supplies native CLI arguments. Use the existing checkout and the local backend; native workflows skip cloning.
- Reserve JOB_OUTPUT for the fresh per-run evidence directory. Native workflows write outputs there; do not interpolate untrusted strings into shell commands. Parameters are ordinary values, not executable shell text.
- The standalone CLI executes multiple workflows sequentially; use native steps for parallel work. No custom parallel scheduler.
- PR request: an owner asks for an exact open same-repository PR head, not an implicit synthetic merge candidate. Report PR identity and actual tested revision. Refuse a changed head before dispatch and a different checkout.
- Merge: separate owner command, expected head and existing route/merge method, native branch protection. No automatic DEV verification or build after the merge.
- DEV job: explicit owner request for the exact integrated DEV revision. No automatic DEV push or PR build.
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

Record aggregate invocation timing and exit code, logs, native JUnit files and requested workflow names. Keep job.json and native test evidence in the per-run artifact groups. Publication of job output [not-built]: job evidence is not a full build manifest.

## Decisions

- Native workflows define build work; repository operations and publication are separate.
- Execute the requested PR head, not a synthetic merge commit.
