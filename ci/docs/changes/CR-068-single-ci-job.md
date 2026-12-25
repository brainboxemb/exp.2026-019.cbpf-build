---
kind: change_request
component: ci
purpose: Store local build output on the same runner, removing the second CI job.
id: CR-068
title: Single CI job
status: done
requirements: [sys-08, sys-21, hosted-publication-03, hosted-publication-05, commands-06]
---

# CR 068 — Single CI job

## Plan

- Execute and store owner-authorized same-repository CI work on one runner, with repository contents write permission for the combined job. Do not extend execution to fork PRs. The owner accepts the same-repository build as trusted code; command authorization and exact source checks remain.
- Store existing local output directly, without a second checkout, Python setup or artifact download. Keep native artifacts for exact historical recovery, release and Pages.
- Record the actual build phase outcome separately from storage success. Recover old two-job attempts and new single-job attempts using their native evidence.
- Keep stale-source checks, generated-ref leases, manifest validation, failed-build records and independent Pages publication.
- Review workflow contract tests and storage/run-record tests; change only expectations for the explicitly replaced job layout. Add local-output and single-job outcome regressions. Run full source verification, lint, context and docs before activation.
- Benchmark the old and new native runs on comparable job selections. Activate the reviewed commands ref separately after verification.

## Progress

- Baseline DEV `5a32161d546501c0c84650e0103c0d862b98a9c9`: [51554060906](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51554060906), 406 tests and scenarios passed. The reported example shows a 42 s build job and 19 s storage job.

## Report

- [PR #84](https://github.com/brainboxemb/exp.2026-019.cbpf-build/pull/84) merged to DEV. Candidate [51557604213](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51557604213): 416 passing tests/scenarios; lint, context and documentation passed.
- [PR #85](https://github.com/brainboxemb/exp.2026-019.cbpf-build/pull/85) simplified commands and reports. The first activation exposed the missing YAML loader in the stable MAIN listener ([51591681487](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51591681487)); the previous controller was restored. [PR #86](https://github.com/brainboxemb/exp.2026-019.cbpf-build/pull/86) fixed startup without introducing another parser or install step. Candidate [51592320492](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51592320492): 434 passing tests/scenarios, lint and documentation passed.
- Active controller `a4c7e8e0693cca183954237175a36ab7c238bae0`, DEV `10e73ab81f25c16a0248b326526224a8ebb980a9`. [Command run 51592714557](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51592714557) successfully resolved the short command and rendered the full command at the top of the report.
- [Integrated DEV run 51592748552](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51592748552): one runner, 434 passing tests/scenarios, all steps successful; verified local build/context storage with no artifact downloads. Test execution and retained-output status are distinct.

### Observed timing

All runs selected ci-lint, ci-pytest, ci-behave, context and docs. Durations are from GitHub Actions timestamps, not controlled repeated benchmarks.

| Run | Build execution | Runner job time (sum) | Run elapsed (created to updated) |
| --- | ---: | ---: | ---: |
| [51588941496](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51588941496), two jobs | 20 s | 53 s | 67 s |
| [51592320492](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51592320492), two jobs | 21 s | 61 s | 87 s |
| [51592748552](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51592748552), one job | 20 s | 44 s | 54 s |

The new run used 7 s for local storage; the extra runner and immediate artifact downloads are removed. Runner queues and PR/DEV target differences affect elapsed time. MAIN has not been promoted as part of this change.
