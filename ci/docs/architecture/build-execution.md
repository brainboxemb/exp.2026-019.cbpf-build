# Build selection and execution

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

## Selection

### DES_TARGET_SELECTION

The selection design implements the [planning](../requirements/planning-targets.yml) and [resolution](../requirements/adapters-targets.yml) requirements. `planning.targets` owns validation and pure task selection; `adapters.targets` reads the configuration and verified Git comparison and delegates the decision. The adapter depends on planning, not the reverse. The candidate must not weaken its own required verification. This boundary allows policy tests without running build tools.


`build.yml` contains `defaults` (event to named target) and `targets` (build, documentation and publish policy plus optional environment). YAML is parsed safely, rejects duplicate and unknown fields and validates publication constraints. The normal PR default comes from the verified base configuration, not from an unverified candidate change.

| Event or explicit request | Work |
| --- | --- |
| DEV PR, library source or test change | Library build and tests |
| DEV PR, authored site change | Documentation |
| DEV PR, CI implementation or unknown path | Both software packages; site only if selected by documentation policy |
| DEV PR, unchanged policy and only repository README | Empty plan |
| DEV PR, changed/missing base policy or invalid comparison | Full verification, no publication |
| DEV/MAIN push; promotion PR | Full verification; promotion never publishes |
| Explicit `ci`, `library`, `docs`, `context` | Named independent subset |

A shallow PR checkout of depth two contains the candidate and its parents. Verify exact parent identities before comparing paths; use a NUL-delimited native Git diff. Integrated checkout needs only depth one. A missing comparison never proves there are no changes. The legacy `--scope changed` interface still selects docs when library source changes; named target `pr` intentionally selects docs only for authored site changes or a full fallback.

## Execution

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

The graph applies only to tasks in the selected plan. Independent ready tasks can overlap; failed selected prerequisites block their dependents. Dependencies outside a plan do not get silently added. Native tool setup occurs after selection, and a documentation-only or empty plan avoids unnecessary software setup. An empty plan is a recorded skip, not passing library tests.

