# Historical change request: named targets and publication

This is the retained earlier design, not the current operating specification. Paths, proposed interfaces and implementation status are historical. See [architecture](../architecture.md), [storage](../storage.md) and [operating manual](../operations.md).

**Status: accepted design; A and B integrated, B2 storage implementation in progress.** This document describes the intended complete architecture; persistent publication is not yet implemented. It builds on the verified CI, remote commands, reporting and release preparation of EXP 019. No new build engine is proposed.

## 1. Goal and boundaries

A normal PR must build and test automatically. An agent must also be able to explicitly request a different, named build or publication operation without making a commit. Both routes use the same repository configuration and Python implementation. TEST need not generate or publish the complete documentation site. DEV and MAIN must remain independently available. Publishing existing results must never silently rebuild software.

Keep the following separate:

| Responsibility | Owner |
| --- | --- |
| GitHub events, job permissions, checkout, runner and artifact retention | .github/workflows/ci.yml |
| Explicit operator and agent requests | .github/workflows/commands.yml |
| Named targets and default event-to-target mapping | ci/build.yml (proposed) |
| Target validation, affected selection, task ordering, execution | ci/ci_tools/planning and execution |
| Python packages and external tools | Existing native dependency managers and adapters |
| Recording and summary | Existing reporting package |
| Preparing and publishing existing results | ci/ci_tools/publication (proposed) |

The configuration is deliberately limited to named targets and a small set of supported fields. It is not a Makefile replacement language: no shell snippets, arbitrary task graph, recursive dependency resolver, template expressions, cache signatures or user-defined workflow steps. Keep the existing tested executor.

## 2. Concrete repository configuration

The proposed file is `ci/build.yml`. It belongs to the consuming repository, not to the reusable CI package. The following is the complete initial example; the active configuration is ci/build.yml. Publication fields are intent only.

```yaml
# Automatic events select a named target. Manual requests select one explicitly.
defaults:
  pull_request_dev: pr
  pull_request_main: promotion
  push_dev: dev
  push_main: main

# Software selection, documentation and publication are distinct.
# All targets retain Actions evidence and a job summary.
targets:
  pr:
    build: affected
    documentation: changed
    publish: none

  pr-preview:
    build: affected
    documentation: changed
    publish: report
    environment: test

  pr-full:
    build: full
    documentation: full
    publish: full
    environment: test

  promotion:
    build: full
    documentation: full
    publish: none

  dev:
    build: full
    documentation: full
    publish: full
    environment: dev

  main:
    build: full
    documentation: full
    publish: full
    environment: main

  ci:
    build: ci
    documentation: none
    publish: none

  library:
    build: library
    documentation: none
    publish: none

  docs:
    build: none
    documentation: full
    publish: none

  pr-docs:
    build: none
    documentation: full
    publish: documentation
    environment: test
```

| Field | Allowed values and exact meaning |
| --- | --- |
| build | affected: select software tasks from verified Git diff; full: both CI and library build/tests; ci: CI build/unit/Behave; library: library build/tests; none: no software tasks |
| documentation | none: skip site; changed: generate site when its Markdown, configuration or requirements change, or when comparison is unavailable; full: always generate site |
| publish | none: no persistent public output; report: small summary and test overview; documentation: site plus summary; full: site, products, test overview and summary |
| environment | test, dev, main; required for persistent publication, forbidden for publish: none |

All fields except environment are required. No implicit default for unknown or misspelled values. Reject unknown keys, duplicate mapping keys, undefined default targets and inconsistent combinations. For example, a full publication requires complete successful software and documentation evidence; a documentation publication requires a generated site. A report-only target can legitimately select no software tasks.

Use an established safe YAML loader and explicit schema validation. Do not write a YAML parser. Event-to-target mapping is configuration, but safety rules below are Python policy and cannot be bypassed by editing YAML.

For normal PRs, the proposed `documentation: changed` checks authored site changes, not every ordinary library source change. This is an intentional change from the current source-change behavior; DEV and MAIN still regenerate the API reference from the actual source. A developer can request pr-full or pr-docs to inspect documentation earlier. When the comparison is uncertain, fall back to full software and site verification for the normal PR. Keep full DEV/MAIN verification in this increment; do not introduce selective permanent output reuse yet.

## 3. Targets and use cases

| Use case | Target | Software | Site | Persistent output |
| --- | --- | --- | --- | --- |
| Library source PR | pr | Library build and tests | No | None |
| CI source PR | pr | Both packages and tests | No, unless documentation inputs changed | None |
| Site-only PR | pr | None | Yes | None |
| README outside site | pr | None | No | None |
| Inspect candidate report | pr-preview | Affected software | Only if changed | TEST report |
| Inspect complete candidate | pr-full | Both packages and tests | Yes | TEST full |
| Inspect only candidate site | pr-docs | None | Yes | TEST documentation |
| Integrated DEV | dev | Full | Yes | DEV full |
| Promotion PR DEV to MAIN | promotion | Full | Yes | None |
| Integrated MAIN | main | Full | Yes | MAIN full |
| Local infrastructure or library work | ci / library | Requested package | No | None |
| Local site generation | docs | None | Yes | None |
| Restore existing publication | publish TARGET --source RUN_ID | None | None | Validated retained output |
| Release existing MAIN products | release | None | None | GitHub Release |

Actions artifacts and Job Summary are retained for every target, regardless of the public output column. A TEST report does not imply a site build. A failed candidate still has its Actions report, but never replaces the last successful public preview.

## 4. Automatic CI and explicit commands

```mermaid
flowchart TD
    E[Push or pull request] --> C[ci.yml]
    C --> D[Resolve event default in build.yml]
    U[Developer or agent] --> M[commands.yml or manual Actions input]
    M --> R[Validate explicit request]
    R -->|Build request| T[Named target]
    D --> T
    T --> P[Existing Python planner]
    P --> X[Read-only build test and docs]
    X --> A[Build output and Actions summary]
    A -->|Publication requested and valid| W[Trusted publisher]
    R -->|Publish existing output| W
    W --> G[Build storage and Pages]
```

**Normal PR or push:** no comment required. The CI workflow selects the mapped target and records why. Promotion PRs verify only; MAIN publication occurs after integration. After a merge executed with the Actions token, the existing explicit dispatch remains necessary; it selects the same permanent target as the equivalent push, with the exact resulting SHA.

**Manual build:** a human can select the target in Actions; an agent posts a validated comment. Proposed examples (not implemented):

```text
/ci build dev library
/ci build main docs
/ci build pr 21 pr-preview
/ci build pr 21 pr-full
/ci build pr 21 pr-docs
```

Branch or PR identifies the source context; target identifies the work. Neither one implicitly substitutes for the other. The PR number resolves to the current same-repository candidate merge SHA and parents. Read-only CI verifies the requested identity before execution; if it changed, reject the request. Never run PR code in the command job.

A corresponding proposed local interface:

```bash
python -m ci build ci
python -m ci build docs
python -m ci build pr-full
python -m ci publish dev --source RUN_ID --attempt 1
```

Local build uses the current checkout and writes local outputs. A local command does not remotely publish by default, even if the selected target has publication configured. Remote publication is an explicit operation. Existing scope commands remain usable until the migration is complete.

For recovery, `/ci publish dev RUN_ID ATTEMPT` requests publication from existing build evidence; it does not dispatch a new build. Reuse the same configuration to determine the publication profile. Release and cleanup remain explicit commands, not automatic effects of every build.

### Required checks and configuration changes

A manual smaller build must not satisfy the required automatic PR check. The required candidate target is chosen by the trusted target branch configuration, not by a PR comment or a proposed change to its own defaults. When ci/build.yml changes, validate the candidate configuration and run the complete verification as part of the automatic PR check; proposed defaults become active after integration. On pushes, use the integrated configuration. Enforce the minimum verification policy in Python: MAIN and DEV permanent publication and promotion require full successful software and documentation checks. YAML cannot lower this minimum in the initial experiment.

The present repository does not yet enforce merge policy through server-side rulesets. This proposal preserves the existing command guard and does not claim that YAML or a workflow alone prevents an administrator from bypassing the required check. The merge adapter must recognize the automatic required check for the exact candidate; manual preview runs are separately identified.

## 5. Minimal GitHub checkout and data transfer

Fetch only the source revision, configuration, generated files and metadata that the requested operation consumes. A larger checkout, history fetch, artifact download or dependency installation must have an explicit technical reason. This is a requirement for every target, not a configurable optimization that can silently be disabled.

| Operation | Minimum Git data | Other inputs |
| --- | --- | --- |
| Automatic affected PR | Exact candidate merge commit and its immediate parents; checkout depth 2 | Git diff from verified base parent to candidate tree; trusted base build.yml from the already fetched parent |
| Full promotion PR | Exact candidate commit and immediate parents, depth 2 for source/target verification | Only selected tool dependencies |
| Full DEV / MAIN build | Exact integrated commit, depth 1 | Selected requirements and current source |
| Explicit CI / library / docs build on DEV or MAIN | Exact requested commit, depth 1 | Only files and tool groups actually needed by the selected native tools |
| Explicit PR preview or PR docs | Exact candidate and immediate parents, depth 2 | Candidate identity, trusted base configuration and selected tool dependencies |
| Remote command | Trusted MAIN revision, depth 1 | Specific PR, branch, run or tag metadata through GitHub API as required |
| Timing and merge preview | No product-source checkout | Exact run/attempt or PR API response |
| Cleanup | No product-source checkout | Paginated branch/PR metadata required by cleanup policy |
| Publish existing result or release | Trusted publisher code, depth 1; no producer-source checkout | Exact successful run/attempt and required named artifacts |
| Pages snapshot update | Separate checkout of current gh-pages tip, depth 1, no software branches | Existing site tree plus selected new output |
| TEST directory cleanup | Current gh-pages tip, depth 1 | Exact closed PR identity and existing snapshot |

The depth values describe Git history, not directory selection. Depth 1 still includes the current tree. Use the existing repository-local Python package; metadata-only commands may load trusted CI code but must not clone the producer or another repository just to read GitHub metadata.

### Git and checkout rules

- Pin the requested commit and validate the actual checkout SHA. For a PR, validate both parent identities using the shallow candidate and the event/API data; do not compare against an unrelated current branch tip.
- Use checkout depth 1 unless a verified comparison needs the immediate parents (depth 2). Never default to fetch-depth: 0. If a necessary parent is missing, fetch only that exact ref/revision with the minimum required depth. If comparison is still unavailable, select the existing conservative full build; reject an unverifiable source identity rather than building another revision.
- Read trusted base configuration directly from the fetched Git tree; do not check out a second complete base worktree.
- Do not fetch unrelated branches, tags, submodules, LFS objects or repository history. Enable a specific dependency or tag fetch only when a selected tool actually needs it. Resolve release tag identity via API where possible.
- Keep checkout credentials disabled by default. Give only the trusted write operation the credentials required for its task.
- Do not introduce sparse-checkout patterns or partial-clone filters without measured benefit and a known complete input set. A Python package build may need package metadata, source files and README files outside its src directory. Ordinary sparse checkout must not silently omit required inputs.
- Keep the existing current-tree approach for the small experiment; measure checkout bytes/time before adding further directory-level optimizations.

### Artifact and Pages transfer rules

- Select the target before installing dependencies or downloading additional output. Never prepare documentation tools for a report-only operation, and never install software-build tools merely to publish a report.
- Use the exact repository, run ID, attempt and artifact identity. Do not list or download every artifact of a run or retrieve all historical builds. Validate producer identity before downloading.
- Separate a small report/provenance artifact from heavy products or generated documentation when independent consumption justifies it. A TEST report fetches only its report/test summary and provenance; a documentation preview additionally fetches the generated site; a release fetches the verified products and their evidence. Retain the full raw evidence for diagnosis, but do not copy it into Pages by default. Measure packaging and transfer overhead before deciding the final artifact split; do not create an artifact for every individual file.
- The Pages snapshot must preserve unaffected directories. Fetch the current snapshot tree only, not its accumulated history. Native Pages deploys the complete assembled site, so the complete snapshot upload is a real platform requirement; do not pretend it is a directory-only deployment. Avoid re-downloading old build artifacts to reconstruct unchanged environments.
- Use GitHub API queries for exact objects and paginated metadata only as necessary. Do not replace a small API lookup with a repository clone.

### Acceptance and measurements

Record the actual checked-out refs and depth, extra fetch reason (if any), checkout duration, downloaded artifact names/count and bytes, installation duration, publication staging time, upload bytes and deployment time. Distinguish observed metrics from unavailable metrics. Test that affected selection works with a real shallow candidate; full builds work at depth 1; metadata-only operations never fetch product source; report-only publication does not fetch wheels or a site; republishing and cleanup do not build. Verify that missing parents fail safely, and that updating one Pages environment does not fetch old build artifacts for other environments. Compare actual GitHub runs, not merely workflow configuration.

## 6. Build output contract

Keep build results separate from the source tree and from Pages. The proposed standard local output root is `build/`, Git-ignored. One invocation has a unique directory. The host retains the complete directory across four disjoint Actions artifact groups (see [storage design](../storage.md)); the migrated workflow uses build/runs directly, not a second output tree.

```text
build/
  runs/
    <run-id>-<attempt>/
      manifest.json
      run.json
      products/
        ci/
        library/
      documentation/
      tests/
        ci-unit.xml
        library-test.xml
        behave/
      reports/
        summary.md
      logs/
        events.jsonl
        setup.log
        <task>.log
      timing/
        setup.json
```

The folder mapping replaces wheels/site/bdd/log with the standard layout. Stage and release retain read support for previously retained nested artifacts during migration. Preserve current evidence semantics rather than create a second recorder.

The manifest records schema version, producer metadata (repository, target, resolved policies, event, ref, revision, comparison parents when available, run/attempt), overall pass status, and available relative file paths, sizes and SHA-256 hashes. The final report inventories the canonical output directories once; auxiliary staged copies and benchmark samples remain separate. Omitted outputs remain absent, not empty successful products. The existing run.json continues to own detailed execution results; avoid duplicating that entire report.

Every publication reads a completed retained result and checks its actual provenance and required files. No output is copied from the current working tree in place of missing verified evidence. A failed or expired source is an error; rebuilding requires a separately requested build. Partial results are not merged into a permanent full site in this initial design.

## 7. Public storage and Pages

The storage architecture is specified in [generated storage and retention](../storage.md). Full evidence remains in Actions artifacts (30 days). Separate parentless `build`, `run` and `gh-pages` snapshots hold reusable permanent output, bounded run summaries and the current website respectively. All are excluded from topic cleanup. Native Actions deploys the complete website. No new build service, database, external artifact server or extra repo.

```text
pages snapshot/
  index.html
  main/
    index.html
    manifest.json
    documentation/
    tests/index.html
    reports/index.html
    downloads/
  dev/
    index.html
    manifest.json
    documentation/
    tests/index.html
    reports/index.html
    downloads/
  test/
    pr-21/
      index.html
      manifest.json
      tests/index.html
      reports/index.html
      # documentation/ and downloads/ only for selected profiles
```

The publisher copies the existing generated site and selected products. It renders small static index/test/report pages from recorded evidence; this is presentation, not a software or MkDocs rebuild. Public manifests contain only intended public provenance. Raw logs, raw JUnit XML, arbitrary stdout, runner paths and sensitive metadata remain in internal evidence. TEST full publication of candidate HTML and downloads is an explicit owner request, not the default for every PR; review public content and never expose secrets.

A single trusted publisher serializes updates to the snapshot. It loads the current snapshot, replaces only the named environment or PR directory, preserves every other directory, writes an index, validates the requested source is still current, then creates a parentless commit and replaces the ref with an exact Git lease. MAIN and DEV are updated only from their exact successful integrated revision, never from a PR result. TEST is bound to an open PR and its exact candidate. A stale request is refused; an older run must not overwrite newer output.

Deploy the complete assembled snapshot using native GitHub Pages Actions (`upload-pages-artifact`, `deploy-pages`), not an implicit Pages build caused by a token-authored branch push. The site source must be configured for GitHub Actions. A failed staging/validation must leave the previous snapshot unchanged. A failed Pages deployment leaves the last served site available; the committed snapshot can be retried without rebuilding. Record snapshot SHA, producer run, environment, deployment result and timing. A publication is complete only after successful deployment.

The write-capable publisher executes trusted MAIN implementation; no PR scripts, hooks, candidate Python or arbitrary archive paths execute with its token. It validates retained source metadata and safe relative output paths before copying. The existing read-only CI continues to build candidate code. Native job permissions remain separate. The trusted Publication workflow uses the native workflow_run completion event and owner-only manual workflow_dispatch. Its storage job runs MAIN code with scoped contents write/actions read; the separate Pages deployment job uses pages write and id-token write. Pages-disabled repositories still store snapshots. Hosted behavior must be verified in the experiment. Do not grant the ordinary CI job write permissions.

### Cleanup and concurrency

Closing a PR requests removal of its TEST directory only. Never delete DEV, MAIN or release assets. Allow explicit TEST cleanup as a recovery mechanism. Serialize snapshot mutations and deployment; do not rely on a queued Actions request as proof that it ran. GitHub concurrency may replace a pending run; the caller checks each result and retries a missed publication from retained evidence. Re-read current branch and PR identity before retrying. No custom scheduler or persistent job queue.

Keep only the latest successful public output per environment and open PR. Generated branches have one reachable root commit. Retention of run data is independent of Git history; unreachable objects may remain until GitHub housekeeping. GitHub Releases are optional and only for explicit versioned library distribution.

## 8. Implementation and acceptance plan

| Increment | Actual change | Verification |
| --- | --- | --- |
| A | Add build.yml, safe loading and target resolution; retain existing task adapters | Parameterized config validation, event mapping, shallow candidate comparison and Behave use cases; automatic PR still works without comments |
| B | Switch to build/runs layout and manifest | Real shallow build, exact paths, missing outputs, failure evidence, stage/release regression; local and hosted commands match |
| B2 | Define storage contracts, protect generated refs and implement shallow parentless snapshot update | Local bare Git remote: partial update, one reachable commit, concurrent lease refusal, protected source refs |
| C1 | Prepare local publication directory from existing output | TEST report-only, docs-only and full profiles; no build calls; checksum/path validation |
| C2 | Partition hosted artifacts and validate native producer identity before selective download | Disjoint files, exact artifact IDs, safe extraction, stale refusal before/after download, release compatibility; measure actual artifact upload |
| C3 | Assemble durable build/run/Pages snapshots and retention | DEV/MAIN independent, compact run data, preserve other environments and remove expired records |
| D | Native Pages publication from trusted code | Publish MAIN, DEV and two TEST PRs; shallow snapshot checkout; measure transfer and deploy; verify URLs and retained output; concurrent requests and failure/retry preserve existing site |
| E | Wire remote named targets, recovery and TEST cleanup | Real agent comment, exact candidate checks, separate normal required check, closed PR cleanup, republish without build; update existing release tests |

The acceptance tests are initially in the same experiment repository with dummy packages. Test pure planning and publication functions using fixtures and mocks; exercise actual Git, Actions and Pages where necessary. Record measured run IDs and outcomes in [experiment results](results.md), not in this design.

## 9. Decisions to review

1. Confirm this small YAML schema and the proposed named targets.
2. Confirm that normal PRs generate documentation only for authored site changes (or uncertain selection), while full DEV/MAIN generate the complete site.
3. Confirm `build/runs/<id>-<attempt>` as local storage and separate generated build/run/gh-pages snapshots with native Pages deployment.
4. Confirm the initial public content: small TEST reports by explicit request, full DEV/MAIN, no raw logs and no automatic full TEST previews.

Design review accepted. Implement in the listed increments and record actual evidence separately. Persistent publication and Pages configuration are not changed by increment A.
