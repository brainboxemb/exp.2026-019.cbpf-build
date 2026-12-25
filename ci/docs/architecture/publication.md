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
| doc/pr-N | Latest successful verified navigation index of open PR N |
| gh-pages | Published website |
| Actions artifacts | Original output for each attempt, retained 30 days |
| GitHub Releases | Explicit versioned library releases |

[deviates: CR-072] A build branch keeps the latest output of each executed workflow separately, including failed attempts. It also keeps the ten most recent available combined build logs. Currently the entire branch is replaced by each job.

| File or directory | Purpose |
| --- | --- |
| record.json | Entry point: exact source, run, outcome, workflow selection, test totals and evidence status. |
| job.json (or run.json) | Original execution result and measured duration. |
| manifest.json | Inventory and hashes of the original output for verification and recovery. |
| reports/ | Short summary and validated source request identity. |
| tests/ | Native JUnit test reports, if tests ran. |
| logs/ | Execution log and events, when produced. |
| timing/ | Additional timing reports, when produced. |
| products/ | Packages, only when requested. |
| documentation/ | HTML site, only when the docs workflow is selected. |
| context/ | Eight YAML navigation files, only when the context workflow is selected. |

Read record.json first. The original execution record and inventory support evidence validation; do not treat them as separate build results. The latest successful context is also published to the matching doc branch. A failed build does not replace successful context or website publication. The table above describes the current single-attempt layout until CR-072 is implemented.

## Workflow output and log retention [not-built]

Each build branch has a separate directory for each workflow. For example, a job that runs only ci-pytest replaces output/ci-pytest/ and leaves output/docs/ and output/packages/ unchanged.

```text
build/dev/
  record.json
  output/
    ci-lint/
    ci-pytest/
    ci-behave/
    library-pytest/
    context/
    docs/
    packages/
  logs/
    <run>-<attempt>.log
```

Each workflow record identifies the original source commit, run, attempt, result and parameters, including the test selection. A selected workflow that did not execute must not erase its earlier output. The combined job record describes only that job; retained outputs from different attempts do not constitute a successful combined build.

The log directory holds at most ten available combined logs per PR, DEV or MAIN. Order by original run number and attempt; repeated recovery does not add another copy. Keep the original Actions artifacts for 30 days. Exact recovery checks the ordering of each affected workflow, leaves other workflow output untouched and does not publish navigation or HTML.

Implementation must establish workflow ownership and actual execution results from native evidence before enabling this layout. A job-wide exit code is not an individual workflow result. Existing merge, release and publication checks continue to require exact attempt evidence.

## Write rules

- Resolve integrated MAIN or DEV from the native source; resolve PR N from native or validated explicit PR identity and the current same-repository PR head. Reject closed, changed or ambiguous targets. Check source again before pushing.
- Read only the destination ref, at depth one without tags. [deviates: CR-072] Compare run number and attempt for each affected workflow; preserve other output and rotate logs. Current storage replaces the entire branch.
- Stage a commit without parents and push using the exact observed ref lease. The branch has one reachable commit. Never merge build branches. Preserve only the separate workflow outputs and bounded logs described above.
- Keep original Actions artifacts for historical attempts and exact release inputs. No run-history branches, index or scheduled historical reconciliation.
- Generated storage is not a development or merge target. Explicit cleanup removes verified closed PR build and documentation refs; permanent targets remain.

## Artifact groups

The retain-results action partitions output into report (job/run JSON, manifest, summaries), products, documentation, context and diagnostics (logs, tests and timings). Names are build-GROUP-RUN-ATTEMPT. Normal CI storage reads the local output directly and verifies its manifest. Recovery, Pages and releases read the required retained artifact groups. Storage, context, Pages and native release staging share the evidence reader and manifest validation in storage/evidence.py. Each consumer checks its own expected source and destination, while the shared validation checks schema, producer, outcome and original report checksum. Failed build storage remains distinct from successful publication. Missing or invalid output is disclosed in record.json; unverified files are not treated as verified evidence.

## Execution

```mermaid
flowchart TD
    A[Trusted CI controller] --> B[Execute native workflows]
    B --> D[Validate local output on same runner]
    R[Exact owner recovery] --> D
    D --> E[Update matching build branch]
    E --> F[Update verified doc context if present]
    P[Explicit Pages request] --> G[Validate retained output and deploy Pages]
```

For explicit PR and DEV jobs the controller is the reviewed commands ref; the requested source SHA and branch are separate inputs. MAIN runs its trusted workflow. The controller writes the validated request identity to `reports/request.json` before retaining the existing report artifact, including when execution fails after checkout. The fields are repository, run ID, attempt, controller SHA, source SHA, source branch and PR number (zero for integrated jobs). Live storage reads this local record; exact recovery reads the same record from the retained report. The source record is bound to the native attempt and checked against job evidence and the current source. No extra artifact group or runner is needed. Earlier controller attempts without this record remain readable using their original `CI source ...` title format; current titles are not parsed. The owner-authorized combined job checks out the source once and stores its local output after the execution step. It records that step's outcome, not the later storage outcome. Exact recovery reads the retained native step or the completed build job for earlier two-job runs. No polling, completion trigger or scheduled reconciliation.

## Functional navigation index

The context generator derives an index from the exact source checkout, without importing code or rendering HTML. Source paths are classified by product and functional section. The same classification determines input selection, permitted typed relationships and output location. The generator reads source records and contract declarations, validates contract and typed software references, resolves reverse links, then writes the functional index. Validation completes before index output replaces the previous snapshot. The root catalog lists projects by the names and roots declared in pyproject.toml and links to six flat section indexes: use-cases.yml, requirements.yml, module_requirements.yml, architecture.yml, modules.yml and tests.yml. An unnamed repository uses a root product. Together with _manifest.yml and _catalog.yml, the generated index has eight files. It contains navigation and traceability, not copies of authored documentation.

- Use cases: source group, case IDs and titles, derived requirements and declared tests.
- Requirements: system requirement IDs, source paths and declared traceability; no copied requirement text.
- Module requirements: module requirement IDs and source paths, parent system requirements and declared traceability.
- Architecture: source paths and short purposes.
- Modules: source paths, short purposes, public symbol names and relevant contract, document and test links.
- Tests: source paths, short purposes and declared requirement or software targets.
- No mirrored source tree, CR index, copied definitions or catalog pages. Project-local IDs stay separate.

Storage verifies the context manifest and file hashes before replacing the target doc branch. The versioned layout is validated; an earlier retained context can still be recovered without being treated as the new schema.

## Independent publication

Storage directly updates doc/main, doc/dev or doc/pr-N if successful verified context exists. The documentation target follows the validated build target. PR context is accepted from a trusted explicit PR request for the exact current head, with recorded PR and source branch identity. No job implicitly selects context. Failed jobs and jobs without context leave the last successful context unchanged. Pages independently updates gh-pages from a separately requested successful retained run (selected verified products and HTML). Failed or incomplete output must not overwrite those successful publications. Product and context provenance are independently checked against the current source, and older publication snapshots cannot replace newer ones. Explicit TEST publication requires an open verified PR and recorded intent. Release preparation uses the exact successful full MAIN attempt and its original artifact hashes, never an arbitrary latest snapshot.

See [Operations](../operations.md#build-output) for direct access and recovery. Storage success and Pages deployment success are separate outcomes.
