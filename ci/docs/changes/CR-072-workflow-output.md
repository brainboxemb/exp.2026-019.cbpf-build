---
kind: change_request
component: storage
purpose: Preserve independent workflow output and rotate build logs.
id: CR-072
title: Workflow output and build log retention
status: done
requirements: [sys06-02, sys06-03, sys06-04, sys06-06, sys06-09, sys06-13, sys06-14, sys06-15, sys06-16, sys06-17, sys06-18, sys06-19, sys06-20]
---

# CR 072 — Workflow output and build log retention

## Plan

- Store the latest output per executed workflow, separately for each PR, DEV and MAIN.
- Preserve other workflow output, including when a job runs a single test or only generates navigation.
- Retain up to ten combined build logs per PR, DEV and MAIN, ordered by original run and attempt.
- Preserve exact source identity, workflow selection, parameters and actual outcome. Do not infer individual workflow success from an aggregate result.
- Keep existing trusted source checks, exact ref leases, independent publication, merge/release evidence and 30-day artifact retention.
- Define workflow ownership, native per-workflow outcome evidence, partial failure handling and migration of current build branches before changing storage code.
- Verify single-workflow updates, multi-workflow jobs, failure, unexecuted workflows, different revisions and test selections, ten-log rotation, duplicate recovery, older recovery, concurrent updates and exact-attempt merge/release evidence.

## Verification approach

Test the storage behavior locally from source before verifying it on GitHub. Reuse the existing test infrastructure; do not add a simulation framework.

- Unit tests: exercise workflow ownership, output replacement, ordering, and log rotation using temporary files and synthetic run records.
- Integration tests: use a real temporary bare Git repository as the remote. Mock GitHub API responses, native run metadata and artifact downloads at their existing boundaries. Execute the real storage, validation and Git push code.
- Extend `ci/tests/publication/test_snapshot_content.py`, `ci/tests/publication/test_snapshot.py` and `ci/tests/publication/test_hosted_publication.py`. Use small fixture outputs rather than real wheels or HTML. Extend execution tests for native workflow results and repository tests for exact-attempt merge/release evidence as needed.

| Scenario | Expected result |
| --- | --- |
| Job executes multiple workflows | Each workflow has its own output and original execution identity. |
| Job runs only pytest or navigation | Other workflow directories remain byte-for-byte unchanged. |
| Workflow fails | Its actual failure and available diagnostics are stored. |
| Workflow selected but not executed | Previous output for that workflow is unchanged. |
| Different source commits or test selections | Every workflow record identifies the exact commit and parameters; a single test is not a full-suite result. |
| Ten, eleven and twelve attempts | Keep at most ten logs; the oldest is removed when the limit is exceeded. |
| Recover the same attempt twice | No duplicate log; original identity and ordering are preserved. |
| Recover an older attempt | Refuse replacement of newer affected workflow output; leave all data unchanged on refusal. |
| Concurrent updates | A changed ref lease prevents an unsafe overwrite; no silent loss of other output. |
| Merge, release or publication checks | Results from different attempts cannot be combined into successful build evidence. |

The old whole-branch replacement test must change because sys06-04 is intentionally changed. Retain its parentless-commit and isolation checks, and keep the existing incomplete-recovery, source-identity and lease regressions.

Run from the repository root:

```sh
python -m pytest -c ci/pyproject.toml ci/tests/publication ci/tests/execution ci/tests/repository
python -m ruff check --config ci/pyproject.toml ci
python -m ruff format --check --config ci/pyproject.toml ci
python -m pytest -c ci/pyproject.toml ci/tests
python -m behave ci/features
```

These tests do not require live GitHub, MkDocs or actual package builds. The hosted CI job may run the same offline tests when a local checkout is unavailable. After they pass, use an explicitly requested PR job followed by a narrower job on that same PR to verify actual GitHub storage and preserved workflow output. This final check covers the real controller, native result capture, permissions and remote storage; it does not replace the offline acceptance tests.

## Progress

- Requirements and proposed layout recorded and verified in PR #95.
- Implemented combined log retention, native workflow start/exit markers and declared output paths, independent workflow storage and per-workflow recovery ordering. Legacy output is migrated where the original ownership is known, without inferring an individual result.
- [51760544618](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51760544618): 151 publication tests passed; lint/format required corrections.
- [51761222085](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51761222085): 467 pytest tests and four Behave scenarios passed. The native lint workflow failed on formatting while the three other workflows recorded success separately. The actual build/pr-96 snapshot contained independent output and two logs; exact evidence verified. Formatting corrected and additional adapter recovery coverage added.

## Report

- [51762286394](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51762286394), candidate `67301f1d`: 470 pytest tests, four Behave scenarios, Ruff and context passed. Verified native output and build evidence.
- [51762442348](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51762442348): context-only run on the identical source commit. The ci-lint, ci-pytest and ci-behave directory tree hashes were unchanged. Only the context directory changed; five combined logs were retained. No HTML or package build was selected.
- Local bare-Git tests cover rotation through twelve runs and a rerun, independent workflow storage, failure, unexecuted workflows, original revisions and parameters, legacy migration, missing output, exact recovery and repeated recovery. Existing lease, publication and merge/release evidence regressions remain green.
- Remaining deployment action: activate the reviewed recovery implementation on the commands branch separately from the DEV merge. MAIN promotion is not part of CR-072. Older artifacts cannot retrospectively supply individual exit codes or output that was already overwritten.
