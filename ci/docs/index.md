# Repository-local Python build tooling

EXP 019 builds two independent Python packages and exercises one native execution path, from selection through recorded results and optional publication. This site documents the CI tool. The example library is a separate consumer; its authored documentation lives in root docs/.

| Read this | To understand |
| --- | --- |
| [Requirements](requirements.md) | Observable build, storage and documentation contracts |
| [Architecture](architecture.md) | Repository structure, configuration, objects, task dependencies and workflow boundaries |
| [Operations](operations.md) | Commands, PR procedure, remote actions, cleanup and release |
| [Verification](verification.md) | Test scenarios, expected results and how to run tests |
| [Storage](storage.md) | Output layout, provenance, artifacts and generated snapshots |
| [Python reference](reference/build.md) | Source-owned API and links to the functional reference |
| [Experiment history](history/results.md) | Actual run results and earlier design, not current policy |

For changes spanning modules or affecting the public API, start with architecture and the affected inline exception labels. The root `build.yml` holds permanent build policy. The proposed root `job.yml` is intentionally not implemented yet.
