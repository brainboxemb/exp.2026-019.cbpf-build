# Build selection

The purpose is to avoid unnecessary builds while never treating missing evidence as proof that no work is required.

| Trigger or change | Selected work |
| --- | --- |
| DEV PR: only library sources/tests or root pyproject | Library build, tests and API documentation |
| DEV PR: only library tests | Library build and tests |
| DEV PR: site documentation, config or docs dependencies | Documentation only |
| DEV PR: only repository README files or non-site docs/ | No build tasks |
| DEV PR: infrastructure, workflow or unknown file | Both packages and documentation |
| DEV PR: no trustworthy comparison | Both packages and documentation |
| DEV/MAIN push or DEV → MAIN PR | Both packages and documentation |
| Explicit ci, library, docs or all scope | Requested package(s) |

```mermaid
flowchart TD
    A[Build request] --> B{Auto scope?}
    B -->|No| C[Explicit scope]
    B -->|Yes| D{DEV PR and exact parents?}
    D -->|No| E[All checks]
    D -->|Yes| F[Git diff from base to candidate]
    F -->|Unavailable| E
    F -->|Available| G[Changed path policy]
    C --> H[Build plan]
    E --> H
    G --> H
```

The actual Git diff includes removed and added paths for renames. No custom Git parser, new scheduler or external service is required. The adapter verifies the checkout SHA and ordered candidate parents; an invalid comparison falls back to all checks. A successful empty plan is an explicit software skip, not a passed library test. Documentation generation is a separate task. It waits for selected software tests in a full build, but runs independently for a documentation-only selection. Tool installation selects software and/or documentation requirements after planning. Checkout and Python setup still occur, even for an empty plan. Measure their overhead separately.

The test suite includes a real temporary Git repository and controlled Git error responses. The existing Behave scenarios exercise the unchanged planner/executor.

## Planned extension

The table above describes the legacy scope interface. The first named-target increment now reads ci/build.yml, selects software and documentation independently, and uses the trusted PR base configuration. Ordinary library-source PRs no longer generate the site; authored site changes do. Configuration changes or unavailable comparisons force full verification. Full integrated builds use depth 1; PRs use depth 2. See the [target architecture](target-publication-design.md). Publication is still recorded intent only.
