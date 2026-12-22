---
kind: architecture
component: execution
purpose: "How build targets select tasks, how tasks run and how results are reported."
---

# Execution

## Purpose

Turn a build request into the smallest valid set of tasks, run them and report what happened. The task graph does not silently add work.

## Object model

```mermaid
classDiagram
    class BuildRequest {
        scope
        changed_paths
    }
    class Configuration {
        defaults
        targets
    }
    class Target {
        build
        documentation
        publish
        environment
    }
    class BuildPlan {
        tasks
    }
    class TaskRunner {
        <<interface>>
        run(task, log) int
    }
    class SubprocessRunner
    class BuildResult {
        tasks
        passed
    }
    class TaskResult {
        task
        status
        duration_s
        exit_code
        reason
    }
    class RunRecorder
    Configuration "1" o-- "*" Target
    BuildRequest ..> BuildPlan : planner
    Target ..> BuildPlan : selection
    TaskRunner <|.. SubprocessRunner
    BuildPlan ..> TaskRunner : executor
    BuildResult "1" *-- "*" TaskResult
    RunRecorder ..> BuildRequest
    RunRecorder ..> BuildPlan
    RunRecorder ..> BuildResult
```

A request describes desired work; a plan contains selected task identities; results describe what actually happened. These objects do not own external processes. `TaskRunner` supplies the process boundary, allowing the same executor to run native tools or test stubs. The recorder owns the invocation directory, not selection policy.

## Rules for task selection

`planning.targets` validates the policy and selects tasks. `adapters.targets` reads build.yml and the Git comparison, then calls the planner. A candidate cannot weaken the verification required by the base branch. See [planning requirements](../requirements/planning-targets.yml) and [resolution requirements](../requirements/adapters-targets.yml).


`build.yml` contains `defaults` (event to named target) and `targets` (build, documentation and publish policy plus optional environment). YAML is parsed safely, rejects duplicate and unknown fields and validates publication constraints. The normal PR default comes from the verified base configuration, not from an unverified candidate change.

| Event or explicit request | Work |
| --- | --- |
| DEV PR, library source or test change | Library build and tests |
| DEV PR, authored site change | Documentation |
| DEV PR, CI implementation or unknown path | Both software packages; site only if selected by documentation policy |
| DEV PR, unchanged policy and only consumer documentation or repository README | Empty plan |
| DEV PR, changed/missing base policy or invalid comparison | Full verification, no publication |
| DEV/MAIN push; promotion PR | Full verification; promotion never publishes |
| Explicit `ci`, `library`, `docs`, `context` | Named independent subset |

A PR checkout needs depth two to read the candidate and its parents. Check both parent SHAs, then use a native Git diff with NUL-separated paths. A push build needs depth one. If the comparison is missing or invalid, run full verification. The legacy `--scope changed` interface still selects docs when library source changes; named target `pr` intentionally selects docs only for authored site changes or a full fallback.

## How the tasks work together

```mermaid
flowchart TD
    A[CI wheel] --> B[CI pytest]
    A --> C[CI Behave]
    B --> D[Library wheel]
    C --> D
    D --> E[Library pytest]
    B --> F[Documentation]
    C --> F
    E --> F
```

Only selected tasks run. Ready tasks may run in parallel. A failed selected prerequisite blocks its dependants. Do not add a prerequisite that is outside the plan. Install tools after selecting work; an empty plan needs no build tools, and an HTML-only plan needs only documentation tools.


## Reporting

Show the result on the GitHub Actions Summary page without making the reader open every task log. JSON, JUnit and process logs remain the source of truth.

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

Use the [report commands](../operations.md#reports-and-timing) to render retained evidence locally.

The same Markdown is written to summary.md and the native step-summary file.
Rendering never invokes a build, test, merge, or release.

The build report also retains `reports/test-counts.json`: one compact record per test suite, with passed/failed/error/skipped counts or null when unavailable. The raw JUnit files remain in the diagnostics artifact. See [retained artifact groups](publication.md#retained-artifact-groups) for the canonical file partition.
