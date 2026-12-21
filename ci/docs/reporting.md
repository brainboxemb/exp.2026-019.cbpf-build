# Reporting

## Purpose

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

The build report also retains `reports/test-counts.json`: one compact record per test suite, with passed/failed/error/skipped counts or null when unavailable. The raw JUnit files remain in the diagnostics artifact. See [retained artifact groups](storage-design.md#retained-artifact-groups) for the canonical file partition.
