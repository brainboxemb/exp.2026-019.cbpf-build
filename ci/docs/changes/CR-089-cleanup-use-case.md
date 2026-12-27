---
kind: change_request
component: cleanup
purpose: Verify the cleanup use case through the local CLI and real Git refs.
id: CR-089
title: Cleanup use-case verification
status: done
requirements: [cleanup-04, sys03-06, sys03-07, sys03-08, sys03-09, sys03-10]
---

# CR 089 — Cleanup use-case verification

## Plan

- Quality plan #104 (Q10/Q12). Existing cleanup tests cover separate policy and lease operations. Exercise the complete uc03-04 preview/apply flow through the public local CLI, real inspection and cleanup policy, report output and real Git deletion.
- Simulate only the GitHub inventory API and redirect the deletion transport to a temporary bare Git repository. Verify no mutation on preview, deletion of exactly the merged topic, refusal of permanent, protected and active refs, and explicit removal of a reviewed unmerged topic.
- Directly link this use-case test to uc03-04. Preserve all existing policy, remote entry point and stale-lease regressions. No production changes, new requirements or actual repository cleanup.

## Report

- [Final run 51954298207](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51954298207), source `39141584`: 566 native cases, Ruff, context and build/output evidence passed. [PR #115](https://github.com/brainboxemb/exp.2026-019.cbpf-build/pull/115) merged DEV `3789b546`. Earlier attempts found a fixture working-directory issue and formatting; both corrected. Real Git deletion was limited to a temporary repository.
