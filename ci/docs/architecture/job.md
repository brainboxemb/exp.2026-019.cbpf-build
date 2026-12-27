---
kind: architecture
component: execution
purpose: "Explicit job execution and separate merge operations using Woodpecker."
---

# Explicit jobs

## Purpose

Repository-owned standard job definitions live in `.ci/`, alongside `.woodpecker/` and `.github/`. Optional custom requests `job.pr.yml` and `job.dev.yml` live directly in the repository root, and are selected only explicitly. The `ci/` directory contains the reusable CI tool, its tests and documentation. A job specifies the work to execute. Woodpecker runs that work; the CI tool records the result.

## Rules

- Each selected job is a nonempty list of workflow names and a mapping of non-secret string parameters.

| Target | Standard | Explicit custom |
| --- | --- | --- |
| PR | .ci/pr.yml | job.pr.yml |
| DEV | .ci/dev.yml | job.dev.yml |
| MAIN | .ci/main.yml | Not allowed |

- An explicit workflow selection is independent of every job file. Supply one or more names from .woodpecker/ and optional test selectors. The same selection parser is used by the command handler and job execution module. Workflow selection is job data, not a second CLI: split names and `KEY=VALUE` pairs with Python string methods, then check workflow uniqueness, permitted selectors and test paths. Do not convert the data into artificial CLI options merely to use argparse. Resolve files only in the requested checkout. No generated job file, implicit workflows or additional scheduler.
- Test selectors are single directory, file or pytest node ID arguments. The known parameter names and defaults are:

| Workflow | Selector | Default |
| --- | --- | --- |
| ci-pytest | PYTEST_SELECTION | ci/tests |
| ci-behave | BEHAVE_SELECTION | ci/features |
| library-pytest | LIBRARY_SELECTION | tests |

A selector requires its corresponding workflow. Only paths within that test root are accepted; no shell fragments, pytest option strings or extra arguments. MAIN verification never accepts an explicit selection.

- Standard PR, DEV and MAIN requests include `ci-lint` alongside their existing verification workflows. Lint and formatting checks are read-only and use the CI tool's central Ruff configuration.
- Standard selection ignores both custom files. Custom selection reads only the target's own file; absence or invalid contents fail the job. The files are independent; no inheritance, overlay or automatic rewrites. A merge never activates a custom job.
- Root `.woodpecker/<name>.yml` files own commands, step dependencies and tool installation. No replacement custom build.yml, task enum, scheduler or affected-file selection for jobs.
- `python -m ci job` reads the request, checks names and supplies native CLI arguments. Use the existing checkout and the local backend; native workflows skip cloning.
- Reserve JOB_OUTPUT for the fresh per-run evidence directory. Native workflows write outputs there; do not interpolate untrusted strings into shell commands. Parameters are ordinary values, not executable shell text.
- Each repository workflow declares its name and owned output paths at the start of its native shell commands, then sources `ci/ci_tools/execution/workflow_result.sh`. The helper records the start and actual shell exit code. Paths must be disjoint; no marker means no observed execution, and a start without an exit has an unavailable result. The job still invokes Woodpecker once. Invalid workflow evidence, or an observed incomplete or failed workflow contradicting a successful Woodpecker exit, makes the job fail. The report retains the actual Woodpecker exit code separately from that job result. Such evidence is not accepted for verified storage. A missing marker remains unobserved, not an invented result. The original per-attempt artifact paths remain unchanged.
- The standalone CLI executes multiple workflows sequentially; use native steps for parallel work. No custom parallel scheduler.
- PR request: an owner asks for an exact open same-repository PR head, not an implicit synthetic merge candidate. Report PR identity and actual tested revision. Refuse a changed head before dispatch and a different checkout.
- Merge: separate owner command with shared eligibility checks and an exact head guard. GitHub may impose additional restrictions. No automatic DEV verification or build after the merge.
- DEV job: explicit owner request for the exact integrated DEV revision. No automatic DEV push or PR build.
- MAIN verification uses the fixed .ci/main.yml request and the same execution module. Do not publish partial test output as complete products.

## How modules work together

```mermaid
flowchart TD
    A[Owner request] --> B[Stable MAIN listener and active commands ref]
    B --> C[Reviewed controller; exact source checkout and combined build/storage]
    C --> D[Job file or explicit selection]
    E[.woodpecker native workflows] --> F[execution.job]
    D --> F
    F --> G[Woodpecker CLI]
    G --> H[Native reports and files]
    H --> I[Existing artifact retention]
    H --> K[Verified local build and context storage]
    C --> K
    B --> J[Separate guarded merge]
```

The combined job has repository contents write permission for storage; checkout does not persist Git credentials. See [Commands](commands.md) for the trust boundary.

Record the selected request path and SHA-256, or explicit selection and its canonical SHA-256, aggregate invocation timing and exit code, logs, native JUnit files and requested workflow names. Keep job.json and native test evidence in the per-run artifact groups. See [Publication](publication.md) for publication rules.

## Python classes

```mermaid
classDiagram
    class JobExecution {
        root
        output
        expected_revision
        definition
        selection
        result
        run() int
        _check_checkout()
        _select_workflows()
        _run_woodpecker()
        _write_results()
    }
    class RunRecorder {
        output
        event()
    }
    class JobDefinition {
        <<enumeration>>
        PR
        DEV
        MAIN
        PR_CUSTOM
        DEV_CUSTOM
        from_path()
    }
    JobExecution --> JobDefinition : selected file
    JobExecution ..> RunRecorder : creates per run
```

- Create one `JobExecution` for one build. The constructor checks the requested mode; `run()` creates the output directory, checks HEAD, runs Woodpecker and saves the result. Each job has its own request and result.
- `execute_job()` remains a small entry point for existing callers and tests. Job YAML parsing and workflow selection remain functions because they do not hold job state.
- `JobDefinition` in `execution/definition.py` lists the five current job files once, without importing YAML. Both the CLI and the job class use it. A stored report may name a historical file, but that name is never used to select a new job.
- The CLI, native workflow files, report format and exit codes stay the same.

## Decisions

- Native workflows define build work; repository operations and publication are separate.
- Execute the requested PR head, not a synthetic merge commit.
