## Build trigger

| Property | Value |
| --- | --- |
| Target | PR #170 |
| Trigger | Issue comment |
| Requested by | brainboxemb |
| Application | ChatGPT Codex Connector |
| Workflow actor | github-actions&#91;bot&#93; |
| Reason | Final CR-136 qualification after formatter correction |
| Command | /ci job pr 170 db6a921c27db9b89625ef75e6cdce945f9eadae5 ci-lint ci-pytest ci-behave context --reason &quot;Final CR-136 qualification after formatter correction&quot; |
| Source | https://github.com/brainboxemb/exp.2026-019.cbpf-build/issues/63#issuecomment-8151335400 |
| Run / attempt | 52301985194 / 1 |

## Woodpecker job

| Property | Value |
| --- | --- |
| Revision | db6a921c27db9b89625ef75e6cdce945f9eadae5 |
| PR | 170 |
| Workflows | ci-lint, ci-pytest, ci-behave, context |
| Result | passed |
| Exit code | 0 |
| Invocation seconds | 27.15919986700004 |
| Error | — |

## Workflow results

| Workflow | Result | Exit code | Declared output paths |
| --- | --- | --- | --- |
| ci-lint | passed | 0 | — |
| ci-pytest | passed | 0 | tests/ci-unit.xml |
| ci-behave | passed | 0 | tests/behave |
| context | passed | 0 | context |

## Native test reports

| Passed | Failed | Errors | Skipped |
| --- | --- | --- | --- |
| 688 | 0 | 0 | 0 |

### Tests by suite

Only produced native reports are listed.

| Suite | Passed | Failed | Errors | Skipped |
| --- | --- | --- | --- | --- |
| CI unit | 462 | 0 | 0 | 0 |
| CI integration | 222 | 0 | 0 | 0 |
| CI Behave | 4 | 0 | 0 | 0 |
