## Build trigger

| Property | Value |
| --- | --- |
| Target | PR #165 |
| Trigger | Issue comment |
| Requested by | brainboxemb |
| Application | ChatGPT Codex Connector |
| Workflow actor | github-actions&#91;bot&#93; |
| Reason | Final CR-131 qualification after independent integration and unit runs |
| Command | /ci job pr 165 ci-lint ci-pytest ci-behave context --reason &quot;Final CR-131 qualification after independent integration and unit runs&quot; |
| Source | https://github.com/brainboxemb/exp.2026-019.cbpf-build/issues/63#issuecomment-8149595535 |
| Run / attempt | 52290972100 / 1 |

## Woodpecker job

| Property | Value |
| --- | --- |
| Revision | 5d84d33cce1408508dbe8f4d3a8c7ca7743a4082 |
| PR | 165 |
| Workflows | ci-lint, ci-pytest, ci-behave, context |
| Result | passed |
| Exit code | 0 |
| Invocation seconds | 30.898770868999996 |
| Error | — |

## Native test reports

| Passed | Failed | Errors | Skipped |
| --- | --- | --- | --- |
| 676 | 0 | 0 | 0 |

### Tests by suite

Only produced native reports are listed.

| Suite | Passed | Failed | Errors | Skipped |
| --- | --- | --- | --- | --- |
| CI unit | 451 | 0 | 0 | 0 |
| CI integration | 221 | 0 | 0 | 0 |
| CI Behave | 4 | 0 | 0 | 0 |
