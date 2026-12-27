---
kind: architecture
component: publication
purpose: "Direct build output, independent publication and recovery."
---

# Publication

## Purpose

Make the latest output of each workflow and recent build logs directly readable in Git. A run executes a job; the build target determines where its output goes. Published successful output is independent of the latest build result.

## Storage

| Branch or location | Contents |
| --- | --- |
| main, dev | Source and original documentation |
| build/main | Latest workflow output and bounded build logs for MAIN |
| build/dev | Latest workflow output and bounded build logs for DEV |
| build/pr-N | Latest workflow output and bounded build logs for open PR N |
| doc/main, doc/dev | Latest verified navigation index per environment |
| doc/pr-N | Latest successful verified navigation index of open PR N |
| gh-pages | Published website |
| Actions artifacts | Original output for each attempt, retained 30 days |
| GitHub Releases | Explicit versioned library releases |

Each build branch keeps the latest output of each executed workflow separately, including failures, and the ten most recent available combined build logs.

| File or directory | Purpose |
| --- | --- |
| record.json | Latest job's exact source, run, attempt, outcome and evidence; never a combined result from retained workflows. |
| job.json (or run.json), manifest.json | Original latest job report and artifact inventory. The inventory describes the original artifact layout, not the combined Git snapshot. |
| reports/, logs/events.jsonl, timing/ | Latest job's available common reports and diagnostics. |
| output/<workflow>/record.json | Original source commit, run, attempt, actual result, parameters and file hashes of that workflow. |
| output/<workflow>/<original path> | Latest available verified workflow files. |
| logs/build/<run-number>-<attempt>-<run-id>.log | Combined build log with original run identity and source commit; at most ten files. |

For example, a job that runs only ci-pytest replaces output/ci-pytest/ and leaves output/docs/ and output/packages/ unchanged. A selected workflow that did not execute leaves its stored output unchanged. An observed start without an exit code has an unavailable result. Missing or invalid attempt evidence cannot replace verified independent workflow output.

Exact recovery checks the ordering of every affected workflow. An older run may supply a different workflow when that workflow has no newer output; it never replaces the latest job record. Recovery does not update the published navigation index or website. Original Actions artifacts remain available for 30 days and supply exact release and publication inputs.

Legacy attempts without workflow markers remain readable. The first independent update migrates available files from known historical output paths with their original producer and an unavailable individual result; already overwritten results cannot be recovered from Git. An uninstrumented older attempt cannot replace newer independent output.

### Build snapshots and logs

`BuildSnapshot` holds a run's original files and record. Its apply() method checks the previous job record and updates the temporary Git checkout. It compares run and attempt numbers once, stages retained workflow output and logs before replacing the latest job files, and leaves record.json unchanged for older partial recovery. `BuildLogHistory` copies the retained logs, verifies repeated attempts and keeps the ten newest available logs. Both operations work on local files; the Git writer still controls the exact ref lease.

```mermaid
classDiagram
    class BuildSnapshot {
        source
        record
        apply(root)
    }
    class BuildLogHistory {
        root
        destination
        stage(source, old, record)
    }
    BuildStorage ..> BuildSnapshot : supplies checked run
    BuildSnapshot ..> BuildLogHistory : stages logs
    BuildSnapshot ..> WorkflowStorage : stages workflow files
```

### Workflow output

`WorkflowStorage` stages the files for one build branch update. It copies previous workflow directories, or reads the known older flat layout if no independent directories exist. Each `WorkflowOutput` contains one workflow name, its original run record, exit code and file hashes. It checks the stored record before replacement and writes its own files and record.json. An older run cannot replace a newer workflow, and a repeated attempt cannot change its original files or parameters.

```mermaid
classDiagram
    class WorkflowStorage {
        root
        source
        destination
        old
        record
        stage()
    }
    class WorkflowOutput {
        source
        name
        record
        exit_code
        files
        metadata() dict
        check_replacement()
        write()
    }
    WorkflowStorage ..> WorkflowOutput : checks and stages each workflow
```

## Write rules

- Resolve integrated MAIN or DEV from the native source; resolve PR N from native or validated explicit PR identity and the current same-repository PR head. Reject closed, changed or ambiguous targets. Check source again before pushing.
- Read only the destination ref, at depth one without tags. Compare run number and attempt for each affected workflow; preserve other output and rotate logs.
- Stage a commit without parents and push using the exact observed ref lease. The branch has one reachable commit. Never merge build branches. Preserve only the separate workflow outputs and bounded logs described above.
- Keep original Actions artifacts for historical attempts and exact release inputs. The recorded request filename is report metadata, not a job to execute. Validate that it is a relative YAML filename without traversal; do not compare it with a list of previous job filenames. No run-history branches, index or scheduled historical reconciliation.
- Generated storage is not a development or merge target. Explicit cleanup removes verified closed PR build and documentation refs; permanent targets remain.

## Artifact groups

The retain-results action partitions output into report (job/run JSON, manifest, summaries), products, documentation, context and diagnostics (logs, tests and timings). Names are build-GROUP-RUN-ATTEMPT. Normal CI storage reads the local output directly and verifies its manifest. Recovery, Pages and releases read the required retained artifact groups. Storage, context, Pages and native release staging read a RetainedReport from storage/evidence.py. Its manifest() method checks the original report's hash and run details. Its is_main_job property gives Pages and release staging the same full MAIN qualification check. The current MAIN filename comes from JobDefinition; two historical filenames are recognized only in retained evidence, never executed. Remove those compatibility entries only when the corresponding retained reports no longer need to be read. Each consumer checks its own expected source and destination, while the shared validation checks schema, producer, outcome and original report checksum. Failed build storage remains distinct from successful publication. Missing or invalid output is disclosed in record.json; unverified files are not treated as verified evidence.

## Execution

`storage/hosted.py` contains BuildStorage for normal storage and exact recovery. BuildAttempt.read() reads the GitHub attempt and validates the available files without writing refs; both BuildStorage and explicit Pages publication use it. BuildAttempt keeps its source path, checked run, record and target together. Its verify_target() checks the same source again before storage updates Git. Storage writes only build and, for normal successful jobs, navigation refs. Pages writes only its website ref. CIApplication checks the native event and selects BuildStorage or PagesPublication. Its recover_build() method creates BuildStorage in RECOVERY mode. All operations keep the existing `publication.json` report. CIApplication calls `PublicationReport.write()` in `reporting/publication.py` to write the GitHub output flag and publication summary. The CLI only displays the returned report. `AttemptEvidence.read()` in `storage/run_history.py` checks local output and downloaded reports through the same build_record() call. It returns the checked record, download details and any validation error together. It never downloads local output, and reuses a report already downloaded to resolve the requested source. The build_record() check compares the reported job exit with the observed execution-step outcome. If an older failed run lacks a separate execution outcome, its successful job report may still be verified without changing the failed native conclusion. A successful native run cannot have a failed job report.


```mermaid
flowchart TD
    A[Trusted CI controller] --> B[Execute native workflows]
    B --> D[Validate local output on same runner]
    R[Exact owner recovery] --> D
    D --> E[Update matching build branch]
    E --> F[Update verified doc context if present]
    P[Explicit Pages request] --> G[Validate retained output and deploy Pages]
```

```mermaid
classDiagram
    class RetainedReport {
        root
        name
        data
        metadata
        native
        is_main_job
        manifest()
    }
    class BuildAttempt {
        repository
        source
        producer
        record
        target
        read() BuildAttempt
        require_complete()
        verify_target()
    }
    class BuildStorage {
        repository
        run_id
        attempt
        mode
        output
        run() dict
    }
    class StorageMode {
        <<enumeration>>
        CURRENT
        RECOVERY
    }
    class AttemptEvidence {
        transfer
        record
        error
        read() AttemptEvidence
    }
    BuildAttempt ..> AttemptEvidence : reads local or saved report
    AttemptEvidence ..> RetainedReport : validates report
    BuildStorage ..> BuildAttempt : reads and checks
    BuildStorage --> StorageMode
```

For explicit PR and DEV jobs the controller is the reviewed commands ref; the requested source SHA and branch are separate inputs. MAIN runs its trusted workflow. The controller writes the validated request identity to `reports/request.json` before retaining the existing report artifact, including when execution fails after checkout. The fields are repository, run ID, attempt, controller SHA, source SHA, source branch and PR number (zero for integrated jobs). Live storage reads this local record; exact recovery reads the same record from the retained report. The source record is bound to the native attempt and checked against job evidence and the current source. No extra artifact group or runner is needed. Earlier controller attempts without this record remain readable using their original `CI source ...` title format; current titles are not parsed. The owner-authorized combined job checks out the source once and stores its local output after the execution step. It records that step's outcome, not the later storage outcome. Exact recovery reads the retained native step or the completed build job for earlier two-job runs. No polling, completion trigger or scheduled reconciliation.

## Functional navigation index

The context generator derives an index from the exact source checkout, without importing code or rendering HTML. Source paths are classified by product and functional section. The same classification determines input selection, permitted typed relationships and output location. `SourceCatalog` in `documentation/context_sources.py` reads one checkout. Each file has a `SourceRecord` with its project, section, description, symbols, tests and links. SourceCatalog finds the project and section once per file, fills those records, checks requirement IDs and software links, and adds reverse links before ContextIndex writes anything. PythonSource reads one Python file's AST, keeps qualified class and method names, and uses those names in requirement links. Two classes with a run() method therefore have distinct implementation references. `ContextIndex` in `documentation/context.py` reads and groups the validated records. Its write() method writes the eight YAML files without changing the source records. `ContextGenerator` holds the working tree and output directory, reads a fresh index for every run, and replaces the previous generated directory only after all files have been written. Source parsing does not write output; index generation does not reparse source files. Validation completes before index output replaces the previous snapshot. The root catalog lists projects by the names and roots declared in pyproject.toml and links to six flat section indexes: use-cases.yml, requirements.yml, module_requirements.yml, architecture.yml, modules.yml and tests.yml. An unnamed repository uses a root product. Together with _manifest.yml and _catalog.yml, the generated index has eight files. It contains navigation and traceability, not copies of authored documentation.

- Use cases: source group, case IDs and titles, derived requirements and declared tests.
- Requirements: system requirement IDs, source paths and declared traceability; no copied requirement text.
- Module requirements: module requirement IDs and source paths, parent system requirements and declared traceability.
- Architecture: source paths and short purposes.
- Modules: source paths, short purposes, public symbol names and relevant contract, document and test links.
- Tests: source paths, short purposes and declared requirement or software targets.
- No mirrored source tree, CR index, copied definitions or catalog pages. Project-local IDs stay separate.

`ContextLayout` in `documentation/context_layout.py` defines the current schema version, section names and manifest/catalog names once. The generator and the storage reader use the same definition; older schema path rules are confined to this file. Storage verifies the context manifest and file hashes before replacing the target doc branch. Malformed or non-mapping manifest YAML produces a failed storage report; the previous doc ref is kept. The local generator also refuses to overwrite an output directory whose manifest does not establish generator ownership. The versioned layout is validated; an earlier retained context can still be recovered without being treated as the new schema.

```mermaid
classDiagram
    class ContextGenerator {
        root
        build
        output
        run() dict
    }
    class ContextIndex {
        sources
        sections
        write(destination, revision, state) int
    }
    class SourceCatalog {
        root
        records
        contracts
        products
    }
    class SourceRecord {
        source
        product
        section
        metadata
        symbols
        test_cases
        links
        backlinks
        contracts
        add_link()
        add_contract()
    }
    ContextGenerator ..> ContextIndex : reads fresh records and writes YAML
    ContextIndex --> SourceCatalog
    SourceCatalog "1" *-- "*" SourceRecord
```

## Independent publication

Storage directly updates doc/main, doc/dev or doc/pr-N if successful verified context exists. The documentation target follows the validated build target. PR context is accepted from a trusted explicit PR request for the exact current head, with recorded PR and source branch identity. No job implicitly selects context. Failed jobs and jobs without context leave the last successful context unchanged. Pages independently updates gh-pages from a separately requested successful retained run (selected verified products and HTML). Failed or incomplete output must not overwrite those successful publications. Product and context provenance are independently checked against the current source, and older publication snapshots cannot replace newer ones. Explicit TEST publication requires an open verified PR and recorded intent. Release preparation uses the exact successful full MAIN attempt and its original artifact hashes, never an arbitrary latest snapshot.

### Pages publication

`PagesPublication` loads one saved attempt and checks that it has a recorded publication request. `PagesCandidate` keeps the website destination, run, attempt, source directory, checked SHA and run number together. Both local preparation and hosted publication use its stage() and verify() methods. The final check reads the current source again before the Git push; a changed source leaves the previous website intact.

```mermaid
classDiagram
    class PagesPublication {
        repository
        run_id
        attempt
        output
        run() dict
    }
    class PagesCandidate {
        repository
        run
        attempt
        source
        revision
        run_number
        read() PagesCandidate
        stage(destination) dict
        verify()
    }
    PagesPublication ..> BuildAttempt : checks saved output
    PagesPublication ..> PagesCandidate : prepares website
    PagesCandidate --> Publication : destination and profile
```

## Release preparation

`ReleaseOperation` holds the run, attempt, MAIN SHA, version tag, output directory and draft mode. It first checks the native run and downloads its exact report and products. Older combined artifacts remain readable through the same download method. It stages the wheels and checks the library version against the requested tag. A `PreparedRelease` contains the staging directory and verified wheel inventory; its assets property supplies the files for a draft. Only an explicit draft request checks the existing tag and calls gh release create --draft. No tag or public release is created.

```mermaid
classDiagram
    class ReleaseOperation {
        repository
        run_id
        attempt
        revision
        tag
        output
        draft
        run() dict
    }
    class PreparedRelease {
        directory
        evidence_name
        wheels
        assets
    }
    ReleaseOperation ..> PreparedRelease : checks and stages
```

See [Operations](../operations.md#build-output) for direct access and recovery. Storage success and Pages deployment success are separate outcomes.
