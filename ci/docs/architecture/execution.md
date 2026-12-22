---
kind: architecture
component: execution
purpose: "Build selection, task dependencies and results."
---

# Execution

## Purpose

Run only the work requested by the build target. Record which tasks ran and why others did not.

## Rules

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

## Decisions

- No separate scheduler or workflow language.
- Generate navigation independently of HTML and wheel builds.
- Benchmark only on explicit request; ordinary builds run their tasks once.
