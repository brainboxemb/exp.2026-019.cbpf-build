---
kind: change_request
component: publication
purpose: "Expose the latest actual build output per PR, DEV and MAIN directly through Git."
id: CR-053
title: Build output per target
status: in-progress
requirements: [sys-02, sys-21, hosted-publication-01, hosted-publication-02, hosted-publication-03, hosted-publication-04, commands-04]
---

# CR 053 — Build output per target

## Plan

### Goal

A developer or agent must be able to read a job's actual build output directly from GitHub by target, without downloading and extracting an Actions artifact or looking through run branches.

### Storage

| Branch | Contents | Lifetime |
| --- | --- | --- |
| build/pr-N | Latest completed job for open PR N | Until the PR closes |
| build/dev | Latest completed integrated DEV job | Permanent |
| build/main | Latest completed integrated MAIN job | Permanent |
| build123 | Backup of the former shared build branch | Read-only during cutover |

The root contains the original output paths: job.json (or legacy run.json), manifest.json, reports/, tests/, logs/, timing/, context/, products/ and documentation/ when produced. A compact native record.json identifies the exact run, attempt, source and outcome, including early failures without a manifest. Do not mix files from different runs. Keep the original Actions artifacts for historical attempts and exact release inputs. Validate retained file checksums and safe paths; if an artifact is missing or invalid, report the gap rather than claim complete output. Native artifact links remain available.

One build branch is replaced by a parentless commit, using the existing exact-ref lease. Only the matching target is fetched and written; do not check out any other build branch or create an index. An older run number/attempt cannot overwrite a newer completed snapshot. Failed jobs replace older output for diagnosis; published successful products and documentation on the website remain independent. Keep doc/main, doc/dev and gh-pages unchanged by this storage redesign.

### Execution

1. Read the exact completed same-repository CI attempt and its available artifacts.
2. Resolve a PR target from its native PR identity or verified explicit PR request, otherwise resolve integrated DEV or MAIN. Confirm an open PR and its exact head before writing. Do not recreate output for a closed PR.
3. Verify and assemble the actual output under its original relative paths. Store one target snapshot, including failure evidence.
4. Only when independently eligible, publish selected successful output to existing permanent destinations without rebuilding.
5. On explicit cleanup, delete generated build/pr-N refs for closed PRs using the existing SHA guard; keep open PR snapshots, permanent targets and backup refs.

Use the current completion listener and explicit recovery of an exact run/attempt. Remove the periodic run-record reconciliation and new runs/* writes. If the completion trigger is missed, recover the specified attempt explicitly, not the entire run history. The old run and runs/* refs are read-only during cutover; remove them only after the new target storage is verified. Do not restore the former bare build branch.

### Changes and verification

- Update use case UC02-04, system and module requirements, architecture and operations before implementation.
- Reuse the artifact downloader, provenance validation, native record, generated ref writer and cleanup policy. Replace per-attempt storage and remove reconciliation and its command; do not add another service.
- Review and execute publication, artifact extraction, snapshot, cleanup, command and documentation tests. Change only expectations whose storage contract changes. Test target isolation, output paths and checksums, failed attempts, stale writes, closed PR cleanup, exact recovery and permanent-ref protection.
- Run the exact candidate's source-only job. Activate the reviewed trusted implementation and listener separately, then verify actual PR and DEV output and a failed job. Preserve the MAIN product promotion boundary and verify MAIN storage without replacing unrelated outputs.
- Keep build123 until the new storage is verified. No historical run backfill is required.

## Progress

- Baseline DEV `60c9adf95f134a0f636f1ad70ef3790313fbd9b5`. Previous candidate [51157432230](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51157432230): 298 pytest tests and 4 Behave scenarios passed.
- Owner renamed build to build123; verified backup SHA `210847e8491077f8aa15c2f848e336b8b703dc33`. The build/ namespace is available. The old publisher still exists until cutover, so no new historical recovery or bare-build publication has been requested.
- 23 independent run branches were observed before cutover. No existing records or backup refs have been deleted.

- Updated current use case, requirements, architecture and operations to define complete replacement with one parentless commit, no scheduled history collection, and exact target recovery.

- Owner requested cleanup of all retired run branches. Remove independently verified legacy attempt refs on explicit cleanup after activating and checking target storage; the owner also explicitly approved removing the shared run and build123 backups. No source refs or Actions artifacts are affected.

- Owner explicitly authorized deleting build123 and run. build123 was removed with the existing exact-SHA cleanup command ([51164432901](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51164432901)); the ref was independently confirmed absent. The legacy run ref requires the updated reviewed cleanup policy. Added narrow exact-name retirement support and regression tests; automatic cleanup still keeps both backup names unless explicitly requested.

- Candidate [51164729585](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51164729585): 300 pytest passed, 1 failed, 4 Behave passed. Same-attempt corruption was correctly refused but its checksum detail was lost. Preserve the refusal and expose the underlying validation error.

- Corrected candidate [51165055672](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51165055672): 301 pytest and 4 Behave scenarios passed. Integrate with merged CR-054 and verify the combined source before activation.

## Report

Design staged. Implementation and verification pending.
