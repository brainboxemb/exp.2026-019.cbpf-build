---
kind: change_request
component: ci
purpose: "Replace automatic DEV build selection with explicit native Woodpecker jobs."
id: CR-048
title: Explicit PR and DEV jobs with Woodpecker
status: in-progress
requirements: [sys-14, sys-15, sys-16, sys-17, job-01, job-02]
---

# CR 048 — Explicit PR and DEV jobs with Woodpecker

## Plan

### Intended change

Implement UC03-01 (run a PR job), UC03-02 (merge separately) and UC03-03 (run a DEV job). Use the native workflow format verified in EXP-021. The committed job.yml is the only selection of requested work. No automatic DEV integration or build after merge.

### Implementation

1. Add permanent .woodpecker workflows for source tests, context and documentation. Add job.yml and the small job adapter to the existing CI CLI. Reuse the process adapter, run directory and artifact retention. Keep native logs, XML and exact aggregate invocation evidence.
2. Add explicit PR and DEV job requests to the existing trusted owner command interface. Resolve exact head SHA and use a read-only CI dispatch. Keep merge separate, bind expected head and honor native merge restrictions. Do not dispatch DEV work from merge.
3. Verify the migration candidate with native Woodpecker and the existing relevant tests. The legacy path is transitional; keep the existing MAIN verification/publication contracts until the cutover. Promote the trusted command handler before depending on its new commands. Disable automatic DEV PR/push checks and remove redundant build-selection code when callers have migrated.

### Scope and risks

Keep cleanup, release provenance, publication, storage, documentation generation and existing artifact groups. No new service, scheduler, fork experiment, wheel requirement or automatic job selection. Manual job evidence is not a full build manifest; retain it separately until publication understands it. A dispatch request is not a passed job. Do not treat PR head tests as merge-candidate tests.

### Tests

- Review ci/tests/repository/test_remote.py and test_merge.py; verify request authorization, exact revision and independent merge.
- Add job adapter tests for explicit selection, malformed requests, missing workflows, reserved parameter and actual exit status. Execute one native source-test job on GitHub; inspect logs and JUnit.
- Run the existing relevant tests and candidate suite. Change merge expectations only for the explicit DEV workflow contract. Keep MAIN and existing publication tests.
- Final hosted verification: owner requests a PR job; evidence identifies the actual PR and SHA. Separate merge does not dispatch DEV. Owner requests integrated DEV job; verify exact SHA and actual evidence.

## Progress

- Baseline DEV `f278387f9e86530aec1d8ffd1463b30a302bc4d9`: [run 51106204479](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51106204479) succeeded.
- EXP-021 native job adapter passed Linux and Windows in [run 51130284146](https://github.com/brainboxemb/exp.2026-021.woodpecker-ci/actions/runs/51130284146).

- Native job adapter and workflow definitions implemented; explicit command parsing, dispatch and independent DEV merge implemented. A single migration-candidate PR run verifies the native execution path before removing the bootstrap exception.

## Report

- Native job execution: PR 59, [51133741474](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51133741474), 301 pytest tests and 11 Behave scenarios passed. No wheels.
- PR job via comment and explicit DEV job verified in CR-049. DEV merges no longer start a job.
- Remaining: hosted merge through the command interface, MAIN verification, removal of obsolete Python build execution and publication of job evidence.
