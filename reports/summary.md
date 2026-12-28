## Build trigger

| Property | Value |
| --- | --- |
| Target | PR #166 |
| Trigger | Issue comment |
| Requested by | brainboxemb |
| Application | ChatGPT Codex Connector |
| Workflow actor | github-actions&#91;bot&#93; |
| Reason | Final CR-132 qualification after Ruff formatting |
| Command | /ci job pr 166 fc645fadb5fcf9a98578b6e54c8ac14db61e0042 ci-lint ci-pytest ci-behave context --reason &quot;Final CR-132 qualification after Ruff formatting&quot; |
| Source | https://github.com/brainboxemb/exp.2026-019.cbpf-build/issues/63#issuecomment-8150131716 |
| Run / attempt | 52294405031 / 1 |

## Woodpecker job

| Property | Value |
| --- | --- |
| Revision | fc645fadb5fcf9a98578b6e54c8ac14db61e0042 |
| PR | 166 |
| Workflows | ci-lint, ci-pytest, ci-behave, context |
| Result | passed |
| Exit code | 0 |
| Invocation seconds | 25.082708797000002 |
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
