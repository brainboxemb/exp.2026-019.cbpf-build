## Build trigger

| Property | Value |
| --- | --- |
| Target | PR #168 |
| Trigger | Issue comment |
| Requested by | brainboxemb |
| Application | ChatGPT Codex Connector |
| Workflow actor | github-actions&#91;bot&#93; |
| Reason | Verify native collection, authored requirement links and direct module navigation |
| Command | /ci job pr 168 b5d3279c8c100c27c792b7fa7ef86ce5b4bb9438 ci-lint ci-pytest ci-behave context --reason &quot;Verify native collection, authored requirement links and direct module navigation&quot; |
| Source | https://github.com/brainboxemb/exp.2026-019.cbpf-build/issues/63#issuecomment-8150400685 |
| Run / attempt | 52296143384 / 1 |

## Woodpecker job

| Property | Value |
| --- | --- |
| Revision | b5d3279c8c100c27c792b7fa7ef86ce5b4bb9438 |
| PR | 168 |
| Workflows | ci-lint, ci-pytest, ci-behave, context |
| Result | passed |
| Exit code | 0 |
| Invocation seconds | 35.582008415000004 |
| Error | — |

## Native test reports

| Passed | Failed | Errors | Skipped |
| --- | --- | --- | --- |
| 677 | 0 | 0 | 0 |

### Tests by suite

Only produced native reports are listed.

| Suite | Passed | Failed | Errors | Skipped |
| --- | --- | --- | --- | --- |
| CI unit | 451 | 0 | 0 | 0 |
| CI integration | 222 | 0 | 0 | 0 |
| CI Behave | 4 | 0 | 0 | 0 |
