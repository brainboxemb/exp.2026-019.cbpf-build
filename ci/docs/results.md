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

## Next increment

Select before installing tools, retain setup duration within each build report and fail visibly on provisioning errors. An empty plan should not start pip or build/test processes. Checkout and Python setup still run.
