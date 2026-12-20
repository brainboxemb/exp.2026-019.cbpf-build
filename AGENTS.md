# Engineering agreements

- Keep the build infrastructure under ci/ as a normal Python src-layout package with independent tests, not a second repository.
- Keep the root library separately buildable/testable.
- Use native tools and a small process interface; test actual planning/execution with stubs and mocks. Keep actual runner integration separate.
- Keep task logs, timing and result evidence, including failures.
- Topic PRs to dev use squash; dev to main uses merge commit. Require green CI before merging. Native rulesets own enforcement; no custom merge service.
- Source docstrings own class and method documentation. Architecture documents explain collaboration.
- Measure before optimizing; avoid extra tooling until needed.
