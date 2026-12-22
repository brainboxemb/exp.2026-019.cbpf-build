---
kind: architecture
component: execution
purpose: "Execute requested jobs and retain their results."
---

# Execution

## Purpose

Run only the work requested by the user. Use the same build definitions locally and in GitHub Actions.

## Rules

### Local development

Run Python source directly from the checkout. Select individual tests with pytest or Behave. No package build is needed for source tests. See [Operations](../operations.md#test-a-change).

### Job execution

| File | Responsibility |
| --- | --- |
| job.yml | Select workflows and supply parameters. |
| .woodpecker/*.yml | Define commands, dependencies and tool installation. |
| .github/workflows/ci.yml | Start GitHub jobs, check out source, install Woodpecker and retain artifacts. |

- A PR job or DEV job starts only on an explicit request.
- Check out the exact requested revision once, at depth one.
- Use the Woodpecker local backend without cloning again.
- Workflows define the commands and dependencies. Python does not select extra work.
- A DEV merge does not start a job.
- MAIN promotion and integrated MAIN checks execute the fixed `ci/main-job.yml` request. It defines the full verification and package outputs required for publication and release. Ordinary PR and DEV jobs do not use that request.

See [Explicit jobs](job.md) for request validation and parameters.

## How modules work together

```mermaid
flowchart TD
    A[job.yml] --> B[adapters.job]
    C[.woodpecker workflows] --> B
    B --> D[Woodpecker CLI]
    D --> E[Native tools]
    E --> F[Results and logs]
    B --> G[job.json]
    F --> H[Artifact retention]
    G --> H
```

## Reporting

- Retain the requested workflows, parameters, actual revision, exit code and elapsed time in job.json.
- Keep native logs and JUnit reports in the per-run output directory.
- Count tests from native reports. Missing or invalid reports are unavailable, not zero tests.
- Do not infer individual step results from an aggregate exit code.
- Record failed runs as well as successful runs.
- A dispatch request is not a passed job.
- Artifact retention is separate from publication.

## Performance measurement

Read actual job and step timestamps through reporting.hosted. Do not add overlapping job durations to obtain wall-clock time.

## Decisions

- Woodpecker executes build steps; Python handles requests and evidence.
- Keep source tests, packaging and documentation independent.
