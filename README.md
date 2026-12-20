# EXP 019 — CBPF build environment

The root is a small consuming Python library. The repository-local build infrastructure lives entirely in [ci/](ci/README.md). Both packages are built and tested independently. The experiment has no CAD runtime or external test repository.

Development: topic branch → squash PR to DEV → merge-commit PR from DEV to MAIN. See [merge policy](ci/docs/merge-policy.md).
