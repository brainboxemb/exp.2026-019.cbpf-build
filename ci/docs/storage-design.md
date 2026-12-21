# Generated storage and retention (B2)

## Purpose

Avoid accumulating generated content in source branches or Git history. Separate reusable products, run information, the website and temporary diagnostic evidence. The normal CI build remains read-only. No new service or repository.

| Storage | Contents | Lifetime |
| --- | --- | --- |
| main / dev | Source, configuration and authored documentation | Normal Git history |
| build | Latest verified complete MAIN and DEV reusable products and generated documentation, with provenance | Until replaced |
| run | Compact run/test/timing/command summaries; no wheels, generated site or raw logs | Proposed 30 days for individual records; aggregate policy to be verified |
| gh-pages | Latest website snapshot for MAIN, DEV and explicitly published open TEST PRs | Until replaced or PR closed |
| Actions artifacts | Complete per-attempt evidence, including failures and raw logs | Existing 30-day policy |
| GitHub Releases | Explicit versioned library distribution only | Independent of CI |

All three generated branches are reserved, parentless snapshots. No source ancestry, tags, merge or promotion; no ordinary topic cleanup. This bounds reachable history, not immediate GitHub physical storage: unreachable objects can survive server housekeeping.

## Data flow

```mermaid
flowchart TD
    S[Source revision] --> B[Read-only CI build]
    B --> A[Actions evidence]
    A --> V[Trusted validation and selection]
    V --> R[run snapshot: compact evidence]
    V --> P[build snapshot: verified permanent products]
    V --> W[gh-pages snapshot: selected presentation]
    W --> D[Native Pages Actions deployment]
    P --> L[Optional explicit library release]
```

The build snapshot contains only main/ and dev/ with manifest, products and generated documentation. Failed or partial runs never replace complete permanent products. Candidate output remains in Actions artifacts unless explicitly published to TEST. The run snapshot keeps records by run ID and attempt, not a copy of the complete artifact. Keep raw diagnostic logs in Actions. The website contains rendered reports and documentation; avoid duplicating release assets in it. Full publication includes the verified non-release wheels as downloads, as specified by the full profile; report-only and documentation-only never fetch or publish wheels. Release assets remain separate.

## Retained artifact groups

Each completed invocation is partitioned once, retaining canonical relative paths. No full duplicate artifact is uploaded.

| Group | Contents | Consumers |
| --- | --- | --- |
| build-report-RUN-ATTEMPT | manifest.json, run.json, reports/ (Markdown and compact test counts) | All publication profiles; run history; release preparation |
| build-products-RUN-ATTEMPT | products/ | Full publication and explicit library release |
| build-documentation-RUN-ATTEMPT | documentation/ | Documentation and full publication |
| build-diagnostics-RUN-ATTEMPT | logs, raw test XML, timing setup, benchmark/stage and other invocation evidence | Diagnosis only |

Absent groups are not uploaded. All retain the existing 30-day policy. Failures still retain available output. The report group contains compact test counts rather than raw test XML. The trusted downloader requests exact artifact names and IDs, verifies current native run/PR/branch identity, checks safe extraction and manifest hashes, and rechecks freshness after staging. It records actual archive bytes. A writer must revalidate at the time of the ref update; preparation does not lock the source revision.

## Update protocol

1. A trusted writer validates the source run, selected outputs, current revision and destination.
2. Fetch only the destination branch tip at depth one (or initialize a new empty snapshot); do not fetch software branches or tags.
3. Apply only the relevant directory mutation; preserve unrelated environments and records. Expired records and closed PR previews are removed by their explicit retention policy.
4. Stage the resulting tree and create a commit without parents. Push with an exact force-with-lease (including an absent-ref lease on initial creation). Never rewrite MAIN, DEV or topic branches.
5. On rejection, reload the current snapshot and revalidate the producer before retrying. No stale full-tree overwrite.
6. For Pages only, upload/deploy the complete assembled snapshot using native Actions; a branch push alone is not the deployment mechanism. Serialize writers and deployment. Keep the last served site on failure and allow recovery without rebuilding.

Each branch update is independently atomic at the Git ref level, not a transaction across all three branches. Record resulting refs and deployment result; retry only the failed operation. No automatic release on normal build.

## Hosted publication workflow

The trusted MAIN workflow `.github/workflows/publication.yml` reacts to native CI completion and records the exact attempt. Ordinary PRs and unsuccessful builds update run history only. An eligible successful integrated build updates build and gh-pages from a single set of selected downloads. Explicit TEST publication requires an owner request and an eligible recorded TEST target. Native run metadata and current source identity are checked again before each leased push.

The generated site is exported from the staged Git tree without a second checkout; native Pages upload and deployment are separate from CI. The publisher stores snapshots even if Pages is disabled. A repository administrator must enable Settings → Pages → Source: GitHub Actions once. This workflow does not acquire a personal access token or alter repository settings. To recover, use Actions → Publication → Run workflow (MAIN), operation publish with the exact source run and attempt, or redeploy to export the current gh-pages snapshot without any producer artifacts or rebuild. Run history is pruned on updates. Native concurrency serializes publication, but a pending run can be replaced; an explicit request can recover a missed publication.

## Implementation boundary

B2 implements the common Git snapshot update adapter and generated-branch cleanup protection. C1 implements local profile selection and validated staging of public output: report-only consumes manifest/run evidence; documentation adds the existing site; full adds both verified wheels. The local caller supplies independently verified producer identity and current revision. C2 implements hosted artifact partitioning and upload, exact group download, native producer identity and freshness checks and local selective staging. C3 implements local durable build/run/site assembly, compact reports and a 30-day run-record retention policy. The build snapshot uses canonical product paths and hashes from the same validated staging directory; no second artifact transfer. The Pages snapshot replaces only the selected environment or TEST PR. The run snapshot keeps one compact record per native attempt, including failures and explicit missing evidence, and prunes expired records during updates. Native run number and attempt prevent an older result replacing a newer snapshot. D wires trusted hosted storage/publication and native Pages; E wires owner remote commands and automatic TEST cleanup. Actual hosted results and Pages configuration are tracked in experiment results. Validate retention defaults and measure actual bytes and timings on hosted runs. Releases remain the existing explicit library distribution path; no expansion of release functionality in B2–E.
