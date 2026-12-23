# Experiment results

## Baseline: standard flat CI package

PR #1, run [50673329567](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/50673329567), succeeded on the hosted runner. Both wheels were built, 22 infrastructure pytest tests, 6 Behave scenarios and 2 library tests passed. The retained build-evidence artifact was 18,643 bytes.

| Task | Wall time (s) |
| --- | ---: |
| CI wheel | 0.391 |
| CI unit tests | 0.352 |
| CI BDD | 0.089 |
| Library wheel | 0.320 |
| Library tests | 0.138 |
| Total CLI invocation | 1.295 |

These are measured task durations from the run log, not total GitHub turnaround. Queue, environment preparation and artifact retention are additional. A single sample is not a performance benchmark. The PR was squash-merged into DEV.

## Native Git PR selection

[Run 50673674245](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/50673674245) verified the actual DEV candidate diff; planning took 0.00353 s. All 30 pytest tests, 6 Behave scenarios and 2 library tests passed. CLI execution took 1.514 s. Permanent DEV [run 50673875617](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/50673875617) also passed. The PR log timestamps put approximately 2.40 s between starting tool preparation and starting the build, compared with about 1.56 s for the build step and 0.97 s for artifact upload. These are step-boundary approximations, not measured queue or job totals.

## Provisioning after selection

[Run 50674012095](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/50674012095) passed 33 pytest infrastructure tests, six Behave scenarios and two library tests. The full invocation took 6.186 s, including 3.552 s of dependency installation and 0.00536 s of planning. Three new CLI tests prove an empty plan skips pip and task execution, provisioning failure blocks all selected tasks, and a nonempty plan installs once before execution.

## Hosted documentation-only selection

This change updates only this experiment results document. It exercises the real GitHub DEV PR path: no build tools should be installed and no software tasks should execute. Checkout, Python setup and evidence upload remain necessary. [Run 50674127232](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/50674127232) confirmed an empty plan, zero setup and zero task starts; CLI time was 0.00592 s. Evidence artifact: 968 bytes. The docs PR was squash-merged.

## Hosted library-only selection

[Run 50674232171](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/50674232171) selected only library-build and library-test. Six library tests passed. Preparation took 3.435 s; total CLI time including preparation was 4.352 s. Evidence artifact: 5,075 bytes. The PR was squash-merged.

## Parallel execution candidate

The initial baseline was sequential. Use the standard ThreadPoolExecutor for two independent tests on one runner, retaining exact start/end events and separate logs. The default local reference remains one worker; the hosted workflow uses two. Unit tests synchronize two tasks using a barrier rather than relying on arbitrary sleep durations. This proves overlap and failure propagation, not a particular performance improvement. [Run 50674416205](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/50674416205) passed 35 infrastructure pytest tests, six Behave scenarios and six library tests. Unit and Behave processes both started at 20:14:07.268 UTC; the library build started only after both completed. Setup took 2.971 s, total CLI 4.748 s. Permanent DEV [run 50674497173](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/50674497173) passed. This proves overlap, not a statistically controlled speedup.

## End-to-end hosted timings

Read from the actual GitHub Actions run and job API metadata (attempt 1). Seconds are rounded by the provider. CLI times are measured with the monotonic timer.

| Run | Case | Attempt to first job | Job duration | Attempt to job completion | CLI |
| --- | --- | ---: | ---: | ---: | ---: |
| 50673329567 | initial full | 6 | 10 | 16 | 1.295 (setup separate) |
| 50674012095 | full, integrated setup | 7 | 12 | 19 | 6.186 |
| 50674127232 | docs only | 7 | 9 | 16 | 0.006 |
| 50674232171 | library only | 7 | 10 | 17 | 4.352 |
| 50674416205 | two-worker full | 6 | 13 | 19 | 4.748 |

Native setup, queue/scheduling and artifact overhead dominate these tiny fixture workloads. Different samples are not a controlled performance comparison. The new timing command saves exact attempt/job/step evidence after completion. Its mocked API tests verify timestamp calculations and missing intervals; the native API fields were independently inspected for the five observed runs.

## Branch cleanup candidate

The live repository inventory before this change contained DEV, MAIN and seven merged topic branches. Every topic head matched the corresponding merged DEV PR. No open PR existed at inspection time. The cleanup policy therefore has seven initial candidates; no remote deletion was performed. The candidate adds tests for exact-head matching, protected and active branches, complete pagination, read-only preview and a real Git lease against a local bare repository. [Run 50675155926](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/50675155926) caught an event-field name collision; corrected [run 50675226526](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/50675226526) passed 53 pytest tests, six Behave scenarios and six library tests. The native Git lease test passed and permanent DEV [run 50675309175](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/50675309175) succeeded. No remote branches were deleted.

## Reuse candidate

Record the actual wheel manifest and allow explicit local staging of a trusted successful full build without rebuilding. Test refusal of stale, failed, partial and corrupted output. [Run 50675490937](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/50675490937) passed 62 infrastructure pytest tests, six Behave scenarios and six library tests. Permanent DEV [run 50675559242](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/50675559242) passed. Promotion [run 50675611454](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/50675611454) verified actual wheel staging in 0.00174 s with identical hashes. PR #10 merged with two parents (previous MAIN and DEV); permanent MAIN [run 50675672909](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/50675672909) passed. No external publication took place.

## Controlled performance comparison

[Run 50675881805](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/50675881805) executed six full builds of the exact same candidate revision on one prepared hosted runner (Python 3.12.16). All samples passed, including 64 infrastructure pytest tests, six Behave scenarios and six library tests in each full build.

| Pair | One worker execution (s) | Two workers execution (s) |
| --- | ---: | ---: |
| 1 | 1.670 | 1.256 |
| 2 | 1.346 | 1.300 |
| 3 | 1.377 | 1.408 |
| Median | 1.377 | 1.300 |

The two-worker median was 5.65% lower for this tiny warm fixture; the third pair was slower with two workers. No conclusion about real CAD workloads follows. Keep the optional benchmark input and remove the temporary PR trigger. The same run exercised the actual GitHub cleanup preview: nine merged feature branches eligible, DEV, MAIN and the active benchmark branch kept; no errors, duration 1.070 s. Preview used read-only access and deleted nothing. Remove the one-off preview step and its extra permission before integration; normal CI stays lean.

## Documentation generation increment

The next increment adds a distinct documentation task and scope, with MkDocs Material and source-owned API reference from EXP 018. Documentation-only changes select this task and install only its dependencies. The regular task evidence includes the generated site, log and measured duration. [Run 50743811312](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/50743811312) passed 71 CI pytest tests, eight Behave scenarios, six library tests and the strict documentation build (MkDocs 0.79 s). PR #12 was squash-merged and permanent DEV [run 50743890343](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/50743890343) passed.

## Release command candidate

The release command verifies the native successful MAIN CI run, downloads its retained exact attempt artifact and stages it without rebuilding. Draft creation is explicit and requires an existing verified version tag and notes. No public release is created. [PR #13 run 50744225848](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/50744225848) passed 82 CI pytest tests, eight Behave scenarios, six library tests and strict documentation (0.59 s). Permanent DEV run [50744308203](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/50744308203) passed. PR #14 promoted DEV to MAIN with a merge commit; the permanent MAIN run [50744493929](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/50744493929) succeeded and retained artifact `build-evidence-50744493929-1` (724,632 bytes). The native read-only release preparation experiment [50744610270](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/50744610270) successfully downloaded and verified that exact MAIN artifact, checked library version 0.1.0, and staged both wheels with their recorded SHA-256 hashes in 1.649 s. No rebuild or GitHub mutation occurred during release preparation. The draft creation path is covered by mocks only. Remove the temporary workflow step and Actions read permission; ordinary CI must not prepare a release. This final documentation-only change also verifies independent site generation.

## Remote command interface

PR #16 [run 50745976671](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/50745976671) passed 114 infrastructure pytest tests, eight Behave scenarios, six library tests and strict documentation. Permanent DEV [50746072668](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/50746072668) and promotion PR #17 [50746169719](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/50746169719) passed. Permanent MAIN [50746266640](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/50746266640) passed at commit `038277aa2038a736dbfe94358377c82d1a835c3c`.

The actual connector placed an owner-authored `/ci cleanup preview` comment on PR #17. GitHub started [command run 50746280888](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/50746280888), executed the existing cleanup policy on MAIN and returned a result comment. Fourteen merged branches were eligible and two permanent branches kept; Python duration 1.073 s. The subsequent explicit `/ci cleanup apply` [50746349139](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/50746349139) deleted those fourteen branches without errors in 18.771 s, and the actual GitHub branch list confirmed only DEV and MAIN remained. Each deletion used the exact current SHA lease. No extra service or credential secret was needed.

This documentation-only PR is the candidate for exercising remote merge and its separately dispatched permanent verification. The existing CI job remains read-only. Remote merge and release-draft mutation have not yet been verified on GitHub.


## Named targets and generated storage preparation

PR #24 [candidate run 50766677646](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/50766677646) and [DEV 50768270478](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/50768270478) passed the parentless snapshot and cleanup checks. C1 PR #25 [candidate 50768606736](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/50768606736) and [DEV 50768832825](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/50768832825) passed. C2 PR #26 and permanent [DEV 50769950197](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/50769950197) passed 206 unit tests, 11 scenarios and six library tests. Its four actual artifacts: report 6,989 bytes, products 45,318, documentation 739,025 and diagnostics 13,014; total 804,346. C3 PR #27 [candidate 50771017686](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/50771017686) passed 220 unit tests, 11 scenarios and six library tests; permanent [DEV 50771147097](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/50771147097) succeeded. These runs verified local Git snapshot behavior, not hosted Pages deployment.

## First public repository foundation and hosted publication

PR [#29](https://github.com/brainboxemb/exp.2026-019.cbpf-build/pull/29) reorganized the repository and added three documentation checks. DEV run [50784263162](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/50784263162) passed 229 CI pytest cases, 11 Behave scenarios, six library tests and strict MkDocs. PR [#31](https://github.com/brainboxemb/exp.2026-019.cbpf-build/pull/31) promoted the verified baseline via merge commit `1aa6a7dcc04b49433a8f612f670e66359dc40a62`. MAIN CI [50787426215](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/50787426215) passed the same 246 checks. The recorded planning/setup/execution/total times were 0.021/8.206/6.801/15.036 s respectively.

Publication [50787536628](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/50787536628) successfully stored the MAIN output. Direct GitHub tree and manifest inspection confirmed:

| Ref | Snapshot commit | Files | Uncompressed bytes |
| --- | --- | ---: | ---: |
| build | `e6798183d0792683829adcde98b8f1e4996b8c31` | 65 | 3,481,442 |
| run | `96a4328dfa6cdb91401df35154c6d6c7e806979f` | 1 | 1,906 |
| gh-pages | `cc4240324c9cdadb79709a17900f0741fb83aac6` | 69 | 3,483,104 |

Both manifests identify the exact MAIN producer and 246 passing checks; run history contains the matching successful attempt. The website snapshot exists, but native deployment was skipped (Pages disabled). No release, live TEST publication or job.yml implementation is claimed.
