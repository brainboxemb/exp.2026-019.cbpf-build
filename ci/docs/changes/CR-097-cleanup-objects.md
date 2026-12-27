---
kind: change_request
component: cleanup
purpose: Use one branch inventory and typed deletion decisions for cleanup.
id: CR-097
title: Branch inventory and cleanup operation
status: done
requirements: [commands-02, cleanup-01, cleanup-02, cleanup-03, cleanup-04]
---

# CR 097 — Branch inventory and cleanup operation

## Plan

- Replace duplicate protected-branch and open-PR calculations in cleanup policy and inspection with one BranchInventory. Separate human-readable reasons from the decision to check generated files using SnapshotCheck. Keep current legacy-ref rules in one named set.
- CleanupOperation represents one repository and optional reviewed target. Each run reads current branches again. Keep the existing cleanup and cleanup_plan interfaces, Git lease, eligibility rules, CLI, command and JSON report format. Do not delete any real repository branch in tests.
- Review test_cleanup.py and test_remote.py; execute the full existing suite without changing assertions. Add tests for default/protected/open generated refs, typed checks that are not serialized into the report, and a changed target after preview. Keep the real local Git lease and CLI tests.
- Update the existing execution architecture with a class diagram and check generated navigation. Verify the exact candidate before DEV merge.

## Report

- [Final run 52068053025](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52068053025), source `22d92e08`: 622 tests, Ruff, context and build/output checks passed. [PR #126](https://github.com/brainboxemb/exp.2026-019.cbpf-build/pull/126) merged DEV `abeadb4b`. Initial run passed the tests and required formatting in two files. No real branch deletion in tests.
