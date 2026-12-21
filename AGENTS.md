# Engineering agreements

- Keep CI implementation in the generic Python package ci/ci_tools/ with functional subpackages. Use the standard flat setuptools layout. Keep tests, features and docs alongside ci_tools/ inside ci/. Do not use the product-specific cbpf_ci package name. Only the minimal repository-local command entry point belongs at ci/ root.
- Keep the root library separately buildable/testable.
- Use native tools and a small process interface; test actual planning/execution with stubs and mocks. Keep actual runner integration separate.
- Keep task logs, timing and result evidence, including failures.
- Topic PRs to dev use squash; dev to main uses merge commit. Require green CI before merging. Use the repository-local merge command. No merge service or admin bypass.
- Source docstrings own class and method documentation. Architecture documents explain collaboration.
- Workflow YAML must explain its purpose, triggers, permissions, each step and retained outputs. Keep decision logic in tested Python rather than inline shell.
- Measure before optimizing; avoid extra tooling until needed.

- Follow ci/docs/agent-workflow.md for the actual PR, verification, merge and cleanup sequence. Do not report queued or unrelated CI as success.
- Follow ci/docs/release.md for release provenance. Release only explicitly selected, verified MAIN output; no silent rebuild or tag reuse.

- For connector-only execution use ci/docs/remote-commands.md. Never evaluate comment text as shell or run topic code with a write token. Verify separately dispatched CI by exact revision.
