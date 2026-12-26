---
kind: change_request
component: cleanup
purpose: Remove duplicated cleanup execution from the local CLI and remote dispatcher.
id: CR-081
title: Shared cleanup operation
status: done
requirements: [cleanup-04, sys03-06, sys03-07, sys03-08]
---

# CR 081 — Shared cleanup operation

## Plan

- Quality plan [#104](https://github.com/brainboxemb/exp.2026-019.cbpf-build/issues/104), Q03. Both entry points currently implement their own branch-decision loop, deletion error handling and status reporting. Keep one operation in the cleanup package, with existing policy, inspection and exact Git leases unchanged.
- Preserve explicit preview/apply, named target checks, status fields, per-branch error reporting and hosted Git authentication. The dispatcher only translates the command and delegates. The local CLI keeps its existing invocation report.
- Review local and remote cleanup tests, existing real-Git lease regression and branch safety cases. Change mocks only where the responsible operation moved. Add one mixed-outcome test that proves failed, deleted and kept branches are reported accurately.
- Run standard source verification and context. No new dependency, deletion of real branches, publication or MAIN promotion.

## Report

- [Final run 51923863665](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51923863665), source `7a62fd36`: 550 native cases passed; Ruff, context and build/output evidence verified. First run passed the tests but required formatting in two files. [PR #107](https://github.com/brainboxemb/exp.2026-019.cbpf-build/pull/107) merged to DEV `0606811a`; active commands `04845a50` uses its verified tree. No real branch deletion was performed.
