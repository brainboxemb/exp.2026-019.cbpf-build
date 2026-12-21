# Repository-local CI

This experiment implements and verifies a small build environment inside its consuming repository. The Python tooling is under `ci/ci_tools/` and the dummy library under `src/`. Both can be built and tested independently.

| Area | Purpose |
| --- | --- |
| [Development and agent workflow](agent-workflow.md) | Practical GitHub and terminal procedures |
| [Release procedure](release.md) | Verified MAIN output, version tag and distribution |
| [Remote commands](remote-commands.md) | Execute Python remotely through GitHub |
| [Merge policy](merge-policy.md) | Squash to DEV, merge commit to MAIN |
| [Proposed target and publication architecture](target-publication-design.md) | Design for review; named YAML targets, automatic and manual CI, build output and Pages |
| [Build and test control](selection.md) | Select and execute only affected tasks |
| [Reporting](reporting.md) | Human-readable GitHub Actions summaries from recorded evidence |
| [Logging and timing](reference/reporting.md) | Preserve process output, status and elapsed time |
| [Branch cleanup](branch-cleanup.md) | Inspect and remove completed topic branches |
| [Documentation generation](documentation.md) | Generate source-owned API and architecture reference |
| [Artifact reuse](artifact-reuse.md) | Stage verified existing wheels |
| [Experiment results](results.md) | Measured results and verification evidence |

The reference is generated from Python source. The architecture and functional policies are documented separately. No additional build service is required.
