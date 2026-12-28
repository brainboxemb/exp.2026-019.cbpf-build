## Build trigger

| Property | Value |
| --- | --- |
| Target | PR #164 |
| Trigger | Issue comment |
| Requested by | brainboxemb |
| Application | ChatGPT Codex Connector |
| Workflow actor | github-actions&#91;bot&#93; |
| Reason | Final CR-130 qualification after Ruff formatting |
| Command | /ci job pr 164 ci-lint ci-pytest ci-behave context --reason &quot;Final CR-130 qualification after Ruff formatting&quot; |
| Source | https://github.com/brainboxemb/exp.2026-019.cbpf-build/issues/63#issuecomment-8149390384 |
| Run / attempt | 52289682976 / 1 |

## Woodpecker job

| Property | Value |
| --- | --- |
| Revision | 5bfd28d3b4afdd0e75613c995103b06b98017276 |
| PR | 164 |
| Workflows | ci-lint, ci-pytest, ci-behave, context |
| Result | passed |
| Exit code | 0 |
| Invocation seconds | 25.644521504999997 |
| Error | — |

## Native test reports

| Passed | Failed | Errors | Skipped |
| --- | --- | --- | --- |
| 672 | 0 | 0 | 0 |

### Tests by suite

Only produced native reports are listed.

| Suite | Passed | Failed | Errors | Skipped |
| --- | --- | --- | --- | --- |
| CI unit | 451 | 0 | 0 | 0 |
| CI integration | 217 | 0 | 0 | 0 |
| CI Behave | 4 | 0 | 0 | 0 |
