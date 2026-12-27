## Build trigger

| Property | Value |
| --- | --- |
| Target | PR #160 |
| Trigger | Issue comment |
| Requested by | brainboxemb |
| Application | ChatGPT Codex Connector |
| Workflow actor | github-actions&#91;bot&#93; |
| Reason | Qualify real controller source requests and PR recovery without internal mocks |
| Command | /ci job pr 160 ci-lint ci-pytest ci-behave context --reason &quot;Qualify real controller source requests and PR recovery without internal mocks&quot; |
| Source | https://github.com/brainboxemb/exp.2026-019.cbpf-build/issues/63#issuecomment-8123975824 |
| Run / attempt | 52131318987 / 1 |

## Woodpecker job

| Property | Value |
| --- | --- |
| Revision | b6eaa117f74b10216aa1bd122517374fa1ab3a24 |
| PR | 160 |
| Workflows | ci-lint, ci-pytest, ci-behave, context |
| Result | passed |
| Exit code | 0 |
| Invocation seconds | 25.684418173 |
| Error | — |

## Native test reports

| Passed | Failed | Errors | Skipped |
| --- | --- | --- | --- |
| 652 | 0 | 0 | 0 |
