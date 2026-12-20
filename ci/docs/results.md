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

## Next increment

Connect real PR selection to the existing planner; retain explicit comparison evidence and a full fallback. No parallel scheduler or cache changes in this increment.
