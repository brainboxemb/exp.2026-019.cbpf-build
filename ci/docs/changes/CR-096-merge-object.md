---
kind: change_request
component: merge
purpose: Represent a merge request and its checked commit as objects.
id: CR-096
title: Merge operation and plan
status: done
requirements: [merge-01, sys03-01, sys03-02, sys03-03, sys03-04, sys03-05]
---

# CR 096 — Merge operation and plan

## Plan

- Move merge request inputs and the eligibility checks into MergeOperation. Return an immutable MergePlan from check(); run() checks the PR on every call and uses the checked SHA for GitHub's merge request.
- Keep the existing merge_pr entry point, CLI, command syntax, policy and JSON reports. No new gate or branch policy. Separate reading the current PR and applying the merge.
- Review test_merge.py, test_remote.py and the merge Behave scenarios. Run the existing suite without changing assertions. Add tests for two independent objects and a changed head between preview and apply.
- Update the existing execution architecture with the class diagram. Verify lint, pytest, Behave, context and the exact candidate before merge.

## Report

- [Run 52067585900](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52067585900), source `856ef1fd`: 611 tests, Ruff, context and build/output checks passed on the first attempt. [PR #125](https://github.com/brainboxemb/exp.2026-019.cbpf-build/pull/125) merged DEV `580c8f4d`. Independent requests and a changed head after preview verified.
