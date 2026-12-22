# EXP 019 — Repository-local Python build tooling

| Repository status | Details |
| --- | --- |
| Lifecycle | Experimental — build tooling; repository foundation reorganized |
| MAIN | [Verified experimental reference](https://github.com/brainboxemb/exp.2026-019.cbpf-build/tree/main); repository foundation promoted |
| DEV | Current development reference; root build policy and documentation checks |
| Verification | [MAIN: 246 checks](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/50787426215) · [DEV baseline: 246 checks](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/50784263162) · [all runs](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions) |
| Documentation | [Current architecture](ci/docs/architecture.md); CI documentation under ci/docs/; shared specification and consumer documentation under docs/; generated navigation and HTML are separate outputs |
| Release | No production release; root job.yml remains open |

This experiment builds and tests a small example library at the repository root and its own Python tooling under `ci/`. Both have independent `pyproject.toml` files. There is no CAD runtime or external test repository in this experiment.

- [Architecture and repository structure](ci/docs/architecture.md)
- [Run locally and operate the repository](ci/docs/operations.md)
- [Verification specification](ci/docs/verification.md)
- [Output and storage](ci/docs/storage.md)

Root `build.yml` defines permanent build policy. `.github/workflows/ci.yml` is the GitHub integration. A per-PR `job.yml` is not implemented. See [CI package](ci/README.md) for a quick start.
