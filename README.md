# EXP 019 — Repository-local Python build tooling

This experiment builds and tests a small example library at the repository root and its own Python tooling under `ci/`. Both have independent `pyproject.toml` files. There is no CAD runtime or external test repository in this experiment.

- [Architecture and repository structure](ci/docs/architecture.md)
- [Run locally and operate the repository](ci/docs/operations.md)
- [Verification specification](ci/docs/verification.md)
- [Output and storage](ci/docs/storage.md)

Root `build.yml` defines permanent build policy. `.github/workflows/ci.yml` is the GitHub integration. A per-PR `job.yml` is not implemented. See [CI package](ci/README.md) for a quick start.
