# Output, storage and publication

## Purpose

Avoid accumulating generated content in source branches or Git history. Separate reusable products, run information, the website and temporary diagnostic evidence. The normal CI build remains read-only. No new service or repository.

| Storage | Contents | Lifetime |
| --- | --- | --- |
| main / dev | Source, configuration and authored documentation | Normal Git history |
| build | Latest verified complete MAIN and DEV reusable products and generated documentation, with provenance | Until replaced |
| doc/main, doc/dev | Latest verified YAML navigation tree, separate from original source, products and HTML | Until replaced |
| runs/<run-id>-<attempt> | Exactly one compact CI attempt record.json; no wheels, generated site or raw logs | 30 days, expired refs removed by explicit cleanup |
| run | Legacy shared run history, read-only during transition | Preserved until migration or expiry |
| gh-pages | Latest website snapshot for MAIN, DEV and explicitly published open TEST PRs | Until replaced or explicitly removed; automatic closure cleanup pending |
| Actions artifacts | Complete per-attempt evidence, including failures and raw logs | Existing 30-day policy |
| GitHub Releases | Explicit versioned library distribution only | Independent of CI |

All generated branches and the exact run-attempt namespace are reserved, parentless snapshots. No source ancestry, tags, merge or promotion; no ordinary topic cleanup. This bounds reachable history, not immediate GitHub physical storage: unreachable objects can survive server housekeeping.

## Data flow

```mermaid
flowchart TD
    S[Source revision] --> B[Read-only CI build]
    B --> A[Actions evidence]
    A --> V[Trusted validation and selection]
    V --> R[One run-attempt snapshot: compact evidence]
    V --> P[build snapshot: verified permanent products]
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

Each completed invocation is partitioned once, retaining canonical relative paths. No full duplicate artifact is uploaded.

| Group | Contents | Consumers |
| --- | --- | --- |
| build-report-RUN-ATTEMPT | manifest.json, run.json, reports/ (Markdown and compact test counts) | All publication profiles; run history; release preparation |
| build-products-RUN-ATTEMPT | products/ | Full publication and explicit library release |
| build-documentation-RUN-ATTEMPT | documentation/ | Documentation and full publication |
| build-context-RUN-ATTEMPT | context/ (YAML navigation and generated root README) | Independent documentation snapshots |
| build-diagnostics-RUN-ATTEMPT | logs, raw test XML, timing setup, benchmark/stage and other invocation evidence | Diagnosis only |

Absent groups are not uploaded. All retain the existing 30-day policy. Failures still retain available output. The report group contains compact test counts rather than raw test XML. The trusted downloader requests exact artifact names and IDs, verifies current native run/PR/branch identity, checks safe extraction and manifest hashes, and rechecks freshness after staging. It records actual archive bytes. A writer must revalidate at the time of the ref update; preparation does not lock the source revision.

## Update protocol

1. A trusted writer validates the source run, selected outputs, current revision and destination.
2. Fetch only the destination branch tip at depth one (or initialize a new empty snapshot); do not fetch software branches or tags.
3. Apply only the relevant directory mutation; preserve unrelated environments and records. Run retention is evaluated by explicit cleanup, not each publication. The TEST removal adapter exists; automatic closed-PR cleanup is not yet wired.
4. Stage the resulting tree and create a commit without parents. Push with an exact force-with-lease (including an absent-ref lease on initial creation). Never rewrite MAIN, DEV or topic branches.
5. On rejection, reload the current snapshot and revalidate the producer before retrying. No stale full-tree overwrite.
6. For Pages only, upload/deploy the complete assembled snapshot using native Actions; a branch push alone is not the deployment mechanism. Serialize writers and deployment. Keep the last served site on failure and allow recovery without rebuilding.

Each branch update is independently atomic at the Git ref level, not a transaction across the generated branches. Record resulting refs and deployment result; retry only the failed operation. No automatic release on normal build.

## Independent documentation snapshots

The existing read-only CI runs the same context command after a successful integrated build or through the independent context-only target. The report manifest retains the context checksums in `context_files`, separately from the legacy `files` inventory; existing MAIN publishers can still read normal products during migration. The trusted publisher downloads report and context only for context-only runs, validates the exact native revision and inventory, and replaces only the matching `doc/main` or `doc/dev` ref using the existing lease and parentless commit. No source checkout or software execution occurs in the publication job. The root `manifest.yml` adds verified publication identity. Generated records reference original source paths at the exact manifest revision. Original Markdown is not copied. The publisher accepts legacy retained Markdown copies for compatibility. Rendered HTML remains in the existing website storage. Failed or stale producers cannot replace the last valid documentation. Live publication requires the updated publisher on MAIN.

## Hosted publication workflow

The trusted MAIN workflow `.github/workflows/publication.yml` reacts to native CI completion and records the exact attempt. Ordinary PRs and unsuccessful builds publish their own run-attempt record only. An eligible successful integrated build updates build and gh-pages from a single set of selected downloads. Explicit TEST publication requires an owner request and an eligible recorded TEST target. Native run metadata and current source identity are checked again before each leased push.

The generated site is exported from the staged Git tree without a second checkout; native Pages upload and deployment are separate from CI. The publisher stores snapshots even if Pages is disabled. A repository administrator must enable Settings → Pages → Source: GitHub Actions once. This workflow does not acquire a personal access token or alter repository settings. To recover, use Actions → Publication → Run workflow (MAIN), operation publish with the exact source run and attempt, or redeploy to export the current gh-pages snapshot without any producer artifacts or rebuild. Expired run refs are removed by explicit cleanup using the observed exact SHA and native record timestamp. Native concurrency serializes publication, but a pending run can be replaced; an explicit request can recover a missed publication.

## Implementation status

The existing snapshot adapters and publication workflow are active on MAIN; the per-attempt run layout is the CR 042 target and requires verified promotion. [The first hosted publication](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/50787536628) created build, run and gh-pages snapshots for the verified MAIN revision. Native Pages deployment was skipped because Pages is disabled. Hosted TEST publication and recovery are not yet verified. Automatic TEST cleanup and extended remote named-target commands are not implemented. See [actual results](history/results.md). Release remains an explicit versioned-library operation.

## Reporting

### Purpose

Give developers and agents a readable report on the GitHub Actions Summary
page without opening individual task logs. Keep the underlying JSON, JUnit
and process logs as the source of truth. No new runner or external reporting
service is required.

```mermaid
flowchart LR
    A[Existing JSON and JUnit] --> B[Python Markdown renderer]
    B --> C[summary.md in artifact]
    B --> D[GITHUB_STEP_SUMMARY]
    D --> E[Actions Summary page]
```

| Report | Contents |
| --- | --- |
| Build and test | Scope, selection reason, exact revision, task results, phase durations, JUnit counts, produced files |
| Documentation | Documentation task, observed duration and generated site availability |
| Promotion | Staged wheel count and revision |
| Benchmark | Valid completed comparison medians |
| Merge | PR, method, target, head and resulting commit |
| Cleanup | Actual branch decisions, kept/eligible/deleted/failed |
| Release | Source run, tag, status and wheel hashes |
| Remote build | Dispatch requested, not proof of CI success |
| Timing | Actual recorded hosted job intervals |

The report step runs even after earlier failures. Unselected and blocked tasks
are distinct from successful tasks. Missing or malformed JUnit evidence is
shown as unavailable, not zero tests. Counts come from leaf suites; aggregate
JUnit suites are not counted twice. The native job status is a snapshot before
report generation and upload; the Actions conclusion remains authoritative.
Produced files are local observations, not proof of successful artifact upload.
A runner or checkout failure may prevent any report from being produced.

Run locally after extracting evidence:

```bash
python -m ci report --kind build --output RUN_DIR
python -m ci report --kind command --output RUN_DIR
```

The same Markdown is written to summary.md and the native step-summary file.
Rendering never invokes a build, test, merge, or release.

The build report also retains `reports/test-counts.json`: one compact record per test suite, with passed/failed/error/skipped counts or null when unavailable. The raw JUnit files remain in the diagnostics artifact. See [retained artifact groups](#retained-artifact-groups) for the canonical file partition.
