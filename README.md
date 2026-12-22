# EXP-019 — Repository-local CI

Execute explicit jobs using native Woodpecker workflows, manage repository operations and publish verified outputs.

| File | Responsibility |
| --- | --- |
| job.yml | Select requested work and parameters. |
| .woodpecker/ | Permanent build definitions. |
| ci/main-job.yml | Full MAIN verification. |
| .github/workflows/ci.yml | GitHub job orchestration. |
| .github/workflows/commands.yml | Owner command listener. |
| .github/workflows/publication.yml | Verified output publication. |

The CI tool is under ci/; the example library is under src/ and tests/. Both run from source without installing a CI wheel.

See [Architecture](ci/docs/architecture.md), [Operations](ci/docs/operations.md) and [CI runs](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions).
