## Build trigger

| Property | Value |
| --- | --- |
| Target | PR #172 |
| Trigger | Issue comment |
| Requested by | brainboxemb |
| Application | ChatGPT Codex Connector |
| Workflow actor | github-actions&#91;bot&#93; |
| Reason | Final CR-138 verification after Ruff formatting |
| Command | /ci job pr 172 82d0f4e2a24cc2dab77d83fffc5ce3d9c4e94409 ci-lint ci-pytest ci-behave context --reason &quot;Final CR-138 verification after Ruff formatting&quot; |
| Source | https://github.com/brainboxemb/exp.2026-019.cbpf-build/issues/63#issuecomment-8151629193 |
| Run / attempt | 52303760136 / 1 |

## Woodpecker job

| Property | Value |
| --- | --- |
| Revision | 82d0f4e2a24cc2dab77d83fffc5ce3d9c4e94409 |
| PR | 172 |
| Workflows | ci-lint, ci-pytest, ci-behave, context |
| Result | passed |
| Exit code | 0 |
| Invocation seconds | 26.578673988999995 |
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
| 689 | 0 | 0 | 0 |

### Tests by suite

Only produced native reports are listed.

| Suite | Passed | Failed | Errors | Skipped |
| --- | --- | --- | --- | --- |
| CI unit | 462 | 0 | 0 | 0 |
| CI integration | 223 | 0 | 0 | 0 |
| CI Behave | 4 | 0 | 0 | 0 |
