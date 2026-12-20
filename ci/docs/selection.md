# Build selection

The purpose is to avoid unnecessary builds while never treating missing evidence as proof that no work is required.

| Trigger or change | Selected work |
| --- | --- |
| DEV PR: only library sources/tests or root pyproject | Library build and tests |
| DEV PR: only README.md, docs/ or ci/docs/ | No software tasks |
| DEV PR: infrastructure, workflow or unknown file | Both packages |
| DEV PR: no trustworthy comparison | Both packages |
| DEV/MAIN push or DEV → MAIN PR | Both packages |
| Explicit ci, library or all scope | Requested package(s) |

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

The actual Git diff includes removed and added paths for renames. No custom Git parser, new scheduler or external service is required. The adapter verifies the checkout SHA and ordered candidate parents; an invalid comparison falls back to all checks. A successful empty plan is an explicit software skip, not a passed library test. This experiment does not yet build documentation. Tool installation occurs only after selecting nonempty work. Checkout and Python setup still occur, even for an empty plan. Measure their overhead separately.

The test suite includes a real temporary Git repository and controlled Git error responses. The existing Behave scenarios exercise the unchanged planner/executor.
