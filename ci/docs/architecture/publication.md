---
kind: architecture
component: publication
purpose: "Storage, publication rules and recovery."
---

# Publication

## Purpose

Keep the latest usable build, run history, navigation and website separate. Publish existing output without rebuilding.

## Rules

- Publish only verified outputs.
- Read the job record and verify its file inventory. Product publication on MAIN is verified separately from run history.

### Storage

| Branch or location | Contents |
| --- | --- |
| `main`, `dev` | Source, configuration and original documentation |
| `build` | Latest complete MAIN and DEV wheels, HTML and manifests |
| `doc/main`, `doc/dev` | Latest YAML navigation index for each branch |
| `runs/<run-id>-<attempt>` | One `record.json` for that completed CI attempt, independent of other attempts |
| `run` | Legacy history, read-only; never append new records |
| `gh-pages` | Website for MAIN, DEV and explicitly published TEST PRs |
| Actions artifacts | Run output, logs, raw test XML; retained 30 days |
| GitHub Releases | Explicit versioned library releases |

- `build` contains only `main/` and `dev/`, each with `manifest.json`, `products/` and `documentation/`.
- Failed or incomplete builds must not replace a complete build.
- PR output stays in Actions artifacts unless the owner publishes it to TEST.
- Each run branch holds only its own record. Do not fetch other run branches or change `run`. The record includes run ID, attempt, run number, native event, head branch and SHA, timestamps, conclusion, a native Actions link and verified compact job results (workflow names, exit code, observed invocation duration, test counts and, when available, PR number and request file). No raw parameters, logs, XML or wheels are committed. Missing/invalid report evidence is explicitly marked.
- Raw test XML and logs stay in Actions artifacts.
- The website contains rendered reports and documentation. Full publication includes two verified wheels in `downloads/`.
- Report-only and documentation-only publication never download wheels. Release assets are separate.
- Generated branches use commits without parents. Do not merge or tag them.

### Local output contract

```text
build/
  runs/<run-id>-<attempt>/
    job.json
    manifest.json
    products/{ci,library}/
    documentation/
    context/
    tests/
    reports/
    logs/
    timing/
  commands/
  timing/
  publication/
```

- Local invocations use a unique local ID in place of the run ID and attempt.
- Only files actually produced by the selected work exist.
- Git ignores local build output.

### Retained artifact groups

The `retain-results` composite action calls `reporting.partition` to assign each file to exactly one artifact, then uses native GitHub uploads. It does not interpret product formats. All groups use the name `build-<group>-<run-id>-<attempt>`.

| Group | Files | Used for |
| --- | --- | --- |
| report | job.json, manifest.json, run.json, reports/ | Run record, all publication profiles, release |
| products | products/ | Full publication, release |
| documentation | documentation/ | HTML or full publication |
| context | context/ | Navigation index |
| diagnostics | Remaining files, including logs, test XML and timings | Diagnosis |

- Retain nonempty groups for 30 days, including available output from failed builds.
- Keep relative file paths and download only the groups needed.
- Check artifact name, ID, extraction paths and file hashes.

### Which branches may change?

| Request | Branches written |
| --- | --- |
| Failed CI or ordinary PR | Own run branch only |
| Explicit source-test job | Own run branch only; no permanent product or documentation update |
| Successful full MAIN job | Own run branch, matching doc branch if context exists, build, gh-pages |
| Successful current DEV/MAIN context-only build | Own run branch and matching doc branch |
| Explicit TEST report/docs/full publication [partial CR-050] | Own run branch and gh-pages/test/pr-N (directory) |
| Scheduled/explicit run recovery | Only missing or explicitly requested run branches |
| Redeploy website | None; export existing gh-pages |

- Record completed same-repository CI attempts, including failures.
- Refuse stale permanent output and closed or changed TEST PRs.
- TEST publication requires an owner request and a recorded TEST target.
- Keep newer snapshots. Never replace them with an older run.
- A repeated write with identical record content is a no-op. A later missing or invalid report cannot erase previously verified job evidence.

### Rules for writing generated refs

1. Verify the exact successful producer for build, context or website output.
2. Fetch only the destination branch at depth 1, without tags; initialize an empty tree if absent.
3. Replace only the intended directory or run record. Preserve other environments.
4. Stage files and create a commit without parents.
5. Recheck mutable product/context publication targets immediately before the push. Run records use their already verified completed attempt identity.
6. Push only if the destination still has the SHA observed at fetch (or is still absent).
7. If rejected, reload and verify again before retrying.

- Each branch update is separate. Record completed writes even if a later write fails.
- Explicit cleanup removes verified run branches older than 30 days, subject to the [cleanup requirement](../requirements/cleanup.yml).
- Automatic TEST removal on PR closure [not-built].

## How modules work together

```mermaid
flowchart TD
    A[CI workflow finishes] --> B[Publication workflow on MAIN]
    R[Scheduled or owner-requested run recovery] --> D[run_history: report and native run]
    B --> C[hosted_publication.process_run]
    C --> D[run_history: report and native run]
    D --> E[Own run branch]
    C --> F[publication_source.verify_source]
    F --> G[Download requested groups]
    G --> H[snapshot_content]
    H --> I[doc/main or doc/dev]
    H --> J[build]
    H --> K[gh-pages]
    K --> L[Native Pages deployment]
```

- `hosted_publication` selects output and coordinates writes.
- `publication_source` checks the native run, branch or PR and exact revision.
- `artifact_download` downloads only requested artifacts.
- `publication` verifies and stages build and website files.
- `snapshot_content` prepares the files for each destination.
- `snapshot` performs Git fetch, commit and push.

### Navigation snapshots

- `reporting.context` reads Python docstrings, signatures, Markdown, use-case and requirement YAML without importing the software.
- Index each use-case group under its source path and each case under its product-scoped contract ID. Derive system requirement children and declared integration tests from authored references; show missing links per case without inventing coverage. Reuse the existing YAML loader and contract records.
- Generate context independently of HTML. A job generates context only if its request selects the context workflow.
- Store index file hashes in `manifest.json` under `context_files`.
- Publish only report and context for context-only requests.
- Record the original source revision in `manifest.yml`; link to source rather than copying Markdown.
- A filename-based test suggestion is not a declared requirement link.

### Hosted workflow

- `.github/workflows/publication.yml` on MAIN starts after CI completes, on owner dispatch or on a 30-minute schedule.
- Check out the fixed, explicitly activated `commands` ref at depth 1, never the producer's code. Record its resolved SHA. The default-branch listener and reviewed implementation are independent of MAIN product promotion.
- A scheduled invocation reconciles missing run records only. Read the native CI inventory for runs created within 30 days, and existing branch names (not their trees). Consider completed attempts individually, skip already present refs and attempts outside retention, and create at most 20 records per invocation. Manual `/ci run record RUN ATTEMPT` and `/ci run sync` use the same record writer. Older runs can be recovered by exact owner request if native metadata still exists. Do not rebuild or touch product snapshots during reconciliation.
- Download the report once for run history and publication.
- Export the staged website without a second checkout.
- If Pages is enabled, upload the complete website and deploy it using native Actions.
- If Pages is disabled, retain the generated branches anyway.
- Serialize product publication jobs separately from run-only reconciliation so a scheduled scan cannot replace pending product publication. A race for the same run ref is resolved with a leased reload of that ref. GitHub may omit or replace a completion-triggered invocation; scheduled reconciliation restores missing recent run records. Product publication recovery remains explicit.
- Record branch SHAs, write times, artifact bytes and errors in `publication.json`.
- Native Pages deployment [partial CR-042]: successful storage is not proof of a deployed site.

See [Publication and recovery](../operations.md#publication-and-recovery) for commands.

## Decisions

- Do not rebuild during publication or release.
- Keep run records separate from reusable output.
- Keep navigation separate from HTML.
- Releases require an explicit operation.
