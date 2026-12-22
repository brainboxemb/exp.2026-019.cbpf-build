---
kind: architecture
component: publication
purpose: "Direct build output, independent publication and recovery."
---

# Publication

## Purpose

Make the output of the latest completed build directly readable in Git. A run executes a job; the build target determines where its output goes. Published successful output is independent of the latest build result.

## Storage

| Branch or location | Contents |
| --- | --- |
| main, dev | Source and original documentation |
| build/main | Latest completed integrated MAIN output |
| build/dev | Latest completed integrated DEV output |
| build/pr-N | Latest completed output for open PR N |
| doc/main, doc/dev | Latest verified navigation index per environment |
| gh-pages | Published website |
| Actions artifacts | Original output for each attempt, retained 30 days |
| GitHub Releases | Explicit versioned library releases |

Each build branch has this root layout (only files actually produced are present):

```text
record.json
job.json (or run.json)
manifest.json
products/
documentation/
context/
reports/
tests/
logs/
timing/
```

record.json identifies the native run, attempt, run number, source, target, conclusion and available verified job results. It lists missing or invalid output when applicable. The original manifest and paths are retained for direct reading. A failed build replaces the previous output too; the website and navigation snapshots still retain the latest eligible successful publication.

## Write rules

- Resolve integrated MAIN or DEV from the native source; resolve PR N from native or validated explicit PR identity and the current same-repository PR head. Reject closed, changed or ambiguous targets. Check source again before pushing.
- Read only the destination ref, at depth one without tags. Compare run number and attempt; refuse an older snapshot. Delete all previous output before copying the new output.
- Stage a commit without parents and push using the exact observed ref lease. The branch has one reachable commit. Never merge build branches or carry forward files.
- Keep original Actions artifacts for historical attempts and exact release inputs. No run-history branches, index or scheduled historical reconciliation.
- Generated storage is not a development or merge target. Explicit cleanup removes verified closed PR build refs; permanent targets remain.

## Artifact groups

The retain-results action partitions output into report (job/run JSON, manifest, summaries), products, documentation, context and diagnostics (logs, tests and timings). Names are build-GROUP-RUN-ATTEMPT. The publisher reads each needed group once, verifies regular files and paths and validates the manifest hashes. Missing or invalid output is disclosed in record.json; unverified files are not treated as verified evidence.

## Execution

```mermaid
flowchart TD
    A[CI completes] --> B[Trusted publication listener]
    R[Exact owner recovery] --> B
    B --> C[Validate native run and artifacts]
    C --> D[Resolve PR or environment]
    D --> E[Replace only matching build branch]
    E --> F{Eligible successful publication?}
    F -->|Yes| G[Update doc branch and/or website]
    F -->|No| H[Retain build output only]
```

The stable MAIN listener checks out the fixed reviewed commands ref, not producer source. It records that revision. CI itself is read-only. Exact recovery uses the same storage path and can be requested without website publication. If a completion event is missed, recover the exact run; do not rebuild or scan history.

## Independent publication

Successful eligible output may update doc/main or doc/dev (verified context) and gh-pages (selected verified products and HTML). Failed or incomplete output must not overwrite those successful publications. Product and context provenance are independently checked against the current source, and older publication snapshots cannot replace newer ones. Explicit TEST publication requires an open verified PR and recorded intent. Release preparation uses the exact successful full MAIN attempt and its original artifact hashes, never an arbitrary latest snapshot.

See [Operations](../operations.md#build-output) for direct access and recovery. Storage success and Pages deployment success are separate outcomes.
