---
kind: architecture
component: execution
purpose: "Build selection, task dependencies and results."
---

# Execution

## Purpose

Run only the work requested by the build target. Record which tasks ran and why others did not.

## Rules

### Standalone development

[UCG-01 — Standalone CI tool development](../use-cases/ci-tool-development.yml).

| Requested work | Runs | Does not run |
| --- | --- | --- |
| Invoke source | Python function or CLI | Packaging |
| Single unit test | Selected pytest test | Other tests, packaging, live GitHub |
| Single integration test | Selected pytest integration test or Behave scenario | Other tests, packaging, live GitHub |
| Complete source tests | CI pytest and Behave | Consumer build, consumer tests, packaging |

- Source commands run from the repository root. Tests import `ci.ci_tools`.
- Use native pytest node selection for a single test and Behave scenario selection for a single behavioral scenario. Integration tests may use real local Git or process boundaries, or substituted external services. Do not equate every pytest test with a unit test.
- There is no separate unit/integration directory partition today. Choose existing tests by behavior; do not move tests or introduce another selection language merely to match the use cases.
- The complete source suites are `ci/tests/` and `ci/features/`. Fixture repositories used by these tests are not builds of the actual consumer project.
- Source-test commands are in root `CLAUDE.md`.

### GitHub context

[UCG-02 — CI tool in GitHub context](../use-cases/github-context.yml).

GitHub runs the source checkout. An actual workflow run is needed to verify GitHub event and revision handling; local integration tests do not establish that a live workflow works.

### Hosted CI test-only target [partial CR-045]

- The named target `ci-test` in root `build.yml` uses the existing fields: `build: ci-test`, `documentation: none`, `publish: none`.
- `planning.targets` accepts the new build policy and selects exactly `ci-unit` and `ci-bdd`.
- `execution.executor` runs both tasks without adding `ci-build`. The existing rule that dependencies apply only to selected tasks is sufficient.
- `adapters.project` runs the existing pytest and Behave commands from source. Reuse existing tool preparation and the existing JUnit paths.
- Use the existing CI workflow's manual `target` and `expected_revision` inputs. Verify the SHA before execution. No new workflow or remote command grammar.
- Keep `ci`, legacy `--scope ci`, full verification, PR defaults and promotion unchanged.
- Store the report and available diagnostics. Do not produce wheel, HTML or context artifacts. Do not replace permanent build, website or navigation snapshots.
- An automatic PR check still follows the base policy; a successful explicit test-only request is not a substitute for that required check.

```mermaid
flowchart TD
    A[CI tool source] --> B{Requested work}
    B -->|Focused local test| C[Native pytest]
    B -->|Complete local source tests| D[Native pytest and Behave]
    B -->|Hosted ci-test| E[Verify revision]
    E --> F[Select ci-unit and ci-bdd]
    F --> G[Prepare tools]
    G --> H[Run both source suites]
    H --> I[Report and diagnostics]
    B -->|Existing ci target| J[Wheel and both source suites]
```

The target is implemented; exact hosted dispatch verification remains open in [CR 045](../changes/CR-045-independent-ci-tests.md). The direct local source paths already exist.

### Focused test execution [partial CR-046]

- Discover tests locally with pytest `--collect-only`. Select a node ID (including one parameter case), test file or directory. For Behave, select a feature or scenario by its source location.
- Use native runners directly for the shortest local edit-test loop. Do not start a build for test discovery.
- For recorded local or hosted execution, use the optional `--test SELECTOR` to the existing explicit `ci-test` target. A pytest selector under `ci/tests/` runs only `ci-unit`; a feature selector under `ci/features/` runs only `ci-bdd`.
- The selector is a native path/node ID or feature location, not shell text or a new selection language. Validate the path against the checkout and pass it as one argument. Do not allow arbitrary runner flags.
- In the existing manual CI dispatch, use the optional `test_selection` input, require the exact expected revision and reject benchmark mode when selecting a test. Keep automatic PR, push and promotion checks unchanged.
- Retain the requested selector, actual revision, task result and test evidence. A focused run is not evidence that the full suite passed.
- A focused run must not publish products or create wheels, HTML or context output.

[CR 046](../changes/CR-046-focused-tests.md) defines the implementation and verification.

### Manual flows

[UCG-03 — Manual end-to-end flows](../use-cases/manual-flows.yml) defines the scope. Specific sequences are not designed yet. They must not be required for ordinary local test execution.

### Task selection

The root `build.yml` defines named targets. Each selects software, documentation and publication separately.

| Request (default targets) | Work |
| --- | --- |
| DEV PR: library source or tests changed | Library wheel and tests |
| DEV PR: CI website source or configuration changed | HTML site |
| DEV PR: CI code or unknown path changed | Both packages; HTML only if its policy selects it |
| DEV PR: only README or consumer documentation changed | No tasks |
| DEV PR: changed or missing base policy, or unverified Git comparison | Both packages and HTML; no publication |
| DEV or MAIN push | Both packages and HTML |
| DEV-to-MAIN promotion PR | Both packages and HTML; no publication |
| `ci` | CI wheel, pytest, Behave |
| `ci-test` [partial CR-045] | CI pytest and Behave only |
| `library` | Library wheel and pytest |
| `docs` | HTML only |
| `context` | YAML index only |

- PR checkout depth: 2. Push checkout depth: 1.
- `adapters.changes` checks both PR merge parents and reads changed paths using Git.
- `adapters.targets` uses the verified base `build.yml` for automatic DEV PR selection if unchanged.
- `planning.targets` validates configuration and returns the ordered task list.
- Legacy `--scope changed` also builds HTML for library source changes. The named `pr` target does not.

### Task dependencies

```mermaid
flowchart TD
    A[ci-build] --> B[ci-unit]
    A --> C[ci-bdd]
    B --> D[library-build]
    C --> D
    D --> E[library-test]
    B --> F[docs-build]
    C --> F
    E --> F
```

- Dependencies apply only when both tasks are selected.
- Install software tools only for software tasks and MkDocs tools only for HTML. No selected tasks means no build-tool installation.
- Execute tasks in groups. Each group waits for the previous group to finish.
- Independent tasks in a group can run in parallel.
- A failed task blocks its selected dependants; independent tasks still run.

## How modules work together

```mermaid
flowchart TD
    A[cli.build_main] --> B[adapters.targets.resolve]
    B --> C[planning.targets.select]
    C --> D[BuildPlan]
    D --> E[adapters.project.prepare]
    E --> F[execution.executor.execute]
    F --> G[SubprocessRunner]
    F --> I[BuildResult]
    I --> J[RunRecorder.finish]
```

| Task | External tool and input |
| --- | --- |
| ci-build | Python build, package `ci/` |
| ci-unit | pytest, `ci/tests/` |
| ci-bdd | Behave, `ci/features/` |
| library-build | Python build, root package |
| library-test | pytest, `tests/` |
| docs-build | MkDocs strict build, `ci/mkdocs.yml` |

Command definitions: `adapters/project.py`. Python interfaces: [API](../api.yml).

## Reporting

- `RunRecorder` writes `run.json`, task logs and elapsed times.
- pytest and Behave write JUnit XML.
- `reporting.summary` reads these files and writes the same Markdown to `reports/summary.md` and GitHub's job summary.
- Report the revision, selected tasks, selection reason, results, timing and produced files.
- Missing or invalid JUnit results are unavailable, not zero tests. Count leaf suites once.
- `reports/test-counts.json` contains passed, failed, error and skipped counts for each suite.
- Run the report step after failures too. A runner or checkout failure may prevent a report.
- Use the final Actions conclusion, not the earlier job-status snapshot.
- A local file does not prove artifact upload succeeded. A dispatch report does not prove the dispatched build passed.

Separate commands report merge, cleanup, release, staging, remote dispatch and benchmark results. See [Reports and timing](../operations.md#reports-and-timing) and [artifact groups](publication.md#retained-artifact-groups).

## Performance measurement

- `RunRecorder` retains measured planning, setup, execution and total times in seconds; task results retain elapsed time and exit code.
- `reporting.hosted` reads actual job and step timestamps for a completed run attempt. Missing timestamps remain unavailable. Overlapping job durations are not added to derive wall-clock time.
- `execution.benchmark` compares the existing full workload on the same clean revision with one and two workers. Alternate execution order; retain every sample. Do not publish a median for an invalid or failed comparison.
- The benchmark is a full workload measurement, not a pure measurement of CI-tool overhead. A test-only benchmark is not part of CR-045.

## Decisions

- No separate scheduler or workflow language.
- Generate navigation independently of HTML and wheel builds.
- Benchmark only on explicit request; ordinary builds run their tasks once.
