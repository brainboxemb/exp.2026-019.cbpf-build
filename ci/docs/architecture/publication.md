---
kind: architecture
component: publication
purpose: "Where build output and run records are stored and when they may be published."
---

# Publication

## Purpose

Keep reusable products, run evidence, navigation and website output separate. A failed build must never replace good output. The publisher reads existing evidence; it does not build the software.

| Storage | Contents | Lifetime |
| --- | --- | --- |
| main / dev | Source, configuration and authored documentation | Normal Git history |
| build | Latest verified complete MAIN and DEV reusable products and generated documentation, with provenance | Until replaced |
| doc/main, doc/dev | Latest verified YAML navigation tree, separate from original source, products and HTML | Until replaced |
| runs/<run-id>-<attempt> | Exactly one compact CI attempt record.json; no wheels, generated site or raw logs | 30 days, expired refs removed by explicit cleanup |
| run | Legacy shared run history, read-only during transition | Preserved until migration or expiry |
| gh-pages | Latest website snapshot for MAIN, DEV and explicitly published open TEST PRs | Until replaced or explicitly removed; automatic closure cleanup [not-built] |
| Actions artifacts | Complete per-attempt evidence, including failures and raw logs | Existing 30-day policy |
| GitHub Releases | Explicit versioned library distribution only | Independent of CI |

Generated refs hold parentless commits, not source history. Do not merge or tag them. Old Git objects may remain until GitHub collects them.

## How the modules work together

```mermaid
flowchart TD
    S[Source revision] --> B[Read-only CI build]
    B --> A[Actions evidence]
    A --> V[Trusted validation and selection]
    V --> R[One run-attempt snapshot: compact evidence]
    V --> P[build snapshot: verified permanent products]
    V --> N[doc/main or doc/dev: navigation]
    V --> W[gh-pages snapshot: selected presentation]
    W --> D[Native Pages Actions deployment]
    P --> L[Optional explicit library release]
```

The build snapshot contains only main/ and dev/ with manifest, products and generated documentation. Failed or partial runs never replace complete permanent products. Candidate output remains in Actions artifacts unless explicitly published to TEST. Each run-attempt branch contains only its own record.json. Publication does not fetch another run or update the legacy run branch. Keep raw diagnostic logs in Actions. The website contains rendered reports and documentation; avoid duplicating release assets in it. Full publication includes the verified non-release wheels as downloads, as specified by the full profile; report-only and documentation-only never fetch or publish wheels. Release assets remain separate.

## Local output contract

```text
build/
  runs/<run-id>-<attempt>/
    run.json                 # request, plan, actual results
    manifest.json            # exact source and hashes
    products/{ci,library}/   # wheels
    documentation/           # generated site
    tests/                   # raw JUnit
    reports/                 # readable summary and compact counts
    logs/                    # event and per-task logs
    timing/                  # setup evidence
  commands/                  # command evidence
  timing/                    # explicitly collected native timings
  publication/               # publication evidence and staged site
```

Only produced files exist. A failed or empty run does not imply a built wheel or passing test. Generated local output is ignored by Git.

## Retained artifact groups

After each run, put the output files into the groups below. Keep their original relative paths. Upload each file only once.

| Group | Contents | Consumers |
| --- | --- | --- |
| build-report-RUN-ATTEMPT | manifest.json, run.json, reports/ (Markdown and compact test counts) | All publication profiles; run history; release preparation |
| build-products-RUN-ATTEMPT | products/ | Full publication and explicit library release |
| build-documentation-RUN-ATTEMPT | documentation/ | Documentation and full publication |
| build-context-RUN-ATTEMPT | context/ (YAML navigation and generated root README) | Independent documentation snapshots |
| build-diagnostics-RUN-ATTEMPT | logs, raw test XML, timing setup, benchmark/stage and other invocation evidence | Diagnosis only |

Absent groups are not uploaded. All retain the existing 30-day policy. Failures still retain available output. The report group contains compact test counts rather than raw test XML. The trusted downloader requests exact artifact names and IDs, verifies current native run/PR/branch identity, checks safe extraction and manifest hashes, and rechecks freshness after staging. It records actual archive bytes. A writer must revalidate at the time of the ref update; preparation does not lock the source revision.

## Rules for writing generated refs

1. A trusted writer validates the source run, selected outputs, current revision and destination.
2. Fetch only the destination branch tip at depth one (or initialize a new empty snapshot); do not fetch software branches or tags.
3. Change only the files for the selected environment or run. Leave other files untouched. Run retention is evaluated by explicit cleanup, not each publication. The TEST removal adapter exists; automatic closed-PR cleanup is not yet wired.
4. Stage the resulting tree and create a commit without parents. Push with an exact force-with-lease (including an absent-ref lease on initial creation). Never rewrite MAIN, DEV or topic branches.
5. On rejection, reload the current snapshot and revalidate the producer before retrying. No stale full-tree overwrite.
6. For Pages only, upload/deploy the complete assembled snapshot using native Actions; a branch push alone is not the deployment mechanism. Serialize writers and deployment. Keep the last served site on failure and allow recovery without rebuilding.

A branch update either succeeds or leaves that branch unchanged. Updating several branches is not one transaction. Record which updates and deployments succeeded; retry only what failed. No automatic release on normal build.

## Navigation snapshots

The read-only CI runs the context command after a successful integrated build or on an explicit context-only request. The generator reads source docstrings, signatures, Markdown introductions and requirement YAML without importing the software. It keeps declared links separate from filename-based test suggestions. Invalid source leaves the previous index intact. The report manifest retains the context checksums in `context_files`, separately from the legacy `files` inventory; existing MAIN publishers can still read normal products during migration. The trusted publisher downloads report and context only for context-only runs, validates the exact native revision and inventory, and replaces only the matching `doc/main` or `doc/dev` ref using the existing lease and parentless commit. No source checkout or software execution occurs in the publication job. The root `manifest.yml` adds verified publication identity. Generated records reference original source paths at the exact manifest revision. Original Markdown is not copied. The publisher can still read older retained artifacts that include Markdown copies. Rendered HTML remains in the existing website storage. Failed or stale producers cannot replace the last valid documentation. Per-attempt run storage [partial CR-042]: the trusted MAIN publisher still needs promotion and live verification.

## Hosted publication workflow

When CI finishes, `.github/workflows/publication.yml` runs trusted MAIN code and records that run ID and attempt. Ordinary PRs and unsuccessful builds publish their own run-attempt record only. After a successful DEV or MAIN build that requests full publication, download the required artifacts once and update build and gh-pages. Explicit TEST publication requires an owner request and an eligible recorded TEST target. Native run metadata and current source identity are checked again before each leased push.

Export the generated site from the staged Git tree without checking it out again. Pages upload and deployment are separate from CI. The publisher stores snapshots even if Pages is disabled. The workflow uses repository-scoped permissions; it does not change repository settings. See [operations](../operations.md#publication-and-recovery) for Pages configuration and recovery. Expired run refs are removed by explicit cleanup using the observed exact SHA and native record timestamp. GitHub runs publication jobs one at a time, but may replace a waiting job. Use the recovery command if a run was missed.

## Verification boundary

Check each environment against the exact producer run. Native Pages deployment [partial CR-042]: a successful storage job is not proof of a deployed website. Keep verification results in the relevant PR review. A release remains a separate operation.
