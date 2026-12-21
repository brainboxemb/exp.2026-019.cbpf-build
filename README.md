# EXP 019 — Repository-local Python build tooling

| Repository status | Details |
| --- | --- |
| Lifecycle | Experimental — build tooling; repository foundation reorganized |
| MAIN | Earlier verified baseline; not yet promoted to the current DEV structure |
| DEV | Current development reference; root build policy and documentation checks |
| Verification | [MAIN baseline](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/50756826221) · [DEV baseline: 246 checks](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/50784263162) · [all runs](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions) |
| Documentation | [Current architecture](ci/docs/architecture.md); generated HTML in CI artifacts; live Pages disabled |
| Release | No production release; root job.yml and live publication verification remain open |

This experiment builds and tests a small example library at the repository root and its own Python tooling under `ci/`. Both have independent `pyproject.toml` files. There is no CAD runtime or external test repository in this experiment.

- [Architecture and repository structure](ci/docs/architecture.md)
- [Run locally and operate the repository](ci/docs/operations.md)
- [Verification specification](ci/docs/verification.md)
- [Output and storage](ci/docs/storage.md)

Root `build.yml` defines permanent build policy. `.github/workflows/ci.yml` is the GitHub integration. A per-PR `job.yml` is not implemented. See [CI package](ci/README.md) for a quick start.
