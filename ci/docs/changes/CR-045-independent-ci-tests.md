---
kind: change_request
component: ci
purpose: "Run both CI tool source test suites on GitHub without packaging."
id: CR-045
title: Independent CI tool source tests
status: in-progress
requirements: [sys-06, sys-07, sys-08, sys-11, planning-targets-04, adapters-targets-03]
---

# CR 045 — Independent CI tool source tests

## Plan

### Why

Python source tests do not need a wheel. Local pytest and Behave already work independently. The current hosted `ci` target unnecessarily builds a wheel for a developer who wants only test results.

### What changes

- Add `ci-test` to root `build.yml`, with build policy `ci-test`, documentation `none` and publication `none`.
- Accept and select that policy in `ci/ci_tools/planning/targets.py`: exactly `ci-unit` and `ci-bdd`.
- Reuse the existing executor, tool preparation, pytest and Behave commands and report format.
- Request the target using the existing CI workflow's `target` and `expected_revision` inputs.
- Keep the existing `ci` target, legacy scope, required PR checks, DEV/MAIN full builds and publication rules unchanged.
- Do not add a workflow, a separate scheduler, a remote command or arbitrary test arguments.

Architecture: [Execution](../architecture/execution.md#hosted-ci-test-only-target-not-built-cr-045).

### Affected code and tests

| File | Change or check |
| --- | --- |
| `build.yml` | Add the named target |
| `ci/ci_tools/planning/targets.py` | Accept the policy and select two existing tasks |
| `ci/ci_tools/adapters/targets.py` | Review explicit target resolution and no-publication intent |
| `ci/ci_tools/execution/executor.py` | Reuse selected-dependency behavior; no planned change |
| `ci/ci_tools/adapters/project.py` | Reuse native source test commands; no planned change |
| `.github/workflows/ci.yml` | Reuse existing named-target dispatch and exact revision check; no planned change |

- Review: existing target, CLI, executor, report, artifact and publication tests.
- Execute: existing CI pytest and Behave suites; retain full candidate verification.
- May change: add a `ci-test` case to `ci/tests/planning/test_targets.py`; verify that the resolved plan contains only the two tests and no publication. Add a focused execution check only if the existing tests do not prove that dependencies outside the plan are ignored. No changes to existing test expectations.

### Verification

After implementing the target, run from the repository root with dependencies prepared:

```sh
python -m pytest -c ci/pyproject.toml ci/tests/planning/test_targets.py -q --tb=short
python -m pytest -c ci/pyproject.toml ci/tests
python -m behave ci/features
python -m ci build ci-test --prepare --workers 2
```

On GitHub Actions dispatch CI with `target=ci-test`, `expected_revision=<exact commit SHA>`, benchmark disabled. Verify the native conclusion, actual checked-out revision, two task results, JUnit counts and measured timings. Check that the run produces no wheel or HTML artifact and requests no publication. The required full candidate and integrated DEV checks must still pass.

## Progress

- Baseline candidate [51043638372](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51043638372) passed at PR 54 head `5bbb9740babdfc5665c0412a13f2f3e6a9d9c9eb`. Integrated DEV baseline is `1ba4ae77db1c0476971bd626d2122588e4ecf460`; its verification is separate.
- Architecture and module requirements proposed.
- Design candidate [51044652220](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51044652220) passed.
- Implemented the named target and added selection, invalid configuration, hosted resolution and executor regression tests. No workflow or existing test expectations changed.
- Candidate [51046946034](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51046946034) passed on `6dfab65a9bd1a8f4507c58da08fc9ae0b2646fe9`.
- Separated standalone development, GitHub context and manual flows into three use-case groups.

## Report

The target implementation passed candidate CI. A separate exact hosted test-only dispatch and integrated DEV verification are still required. No manual local execution is claimed.
