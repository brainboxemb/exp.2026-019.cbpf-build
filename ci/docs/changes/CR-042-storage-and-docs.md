---
kind: change_request
component: publication
purpose: "Store each CI run on its own branch."
id: CR-042
title: Give each CI run its own branch
status: done
---

# CR 042 — Give each CI run its own branch

## Plan

### Why

All CI run records were stored on a single `run` branch. Publishing one result meant opening and changing that shared collection. Each run should have its own record without touching other runs.

### What changes

| Before | After |
| --- | --- |
| All run records on `run` | One branch `runs/<run-id>-<attempt>` per completed CI attempt |
| One shared collection | One `record.json` per branch, including failed attempts |
| Old run records removed from the shared collection | Explicit cleanup deletes verified run branches older than 30 days |

Use `runs/` rather than `run/` because Git cannot keep the existing `run` branch and create branches below `run/` at the same time. Leave the old branch untouched during the transition.

Keep reusable build products on `build`, navigation on `doc/dev` and `doc/main`, and HTML on `gh-pages`. Keep full logs and test output in Actions artifacts.

The original request also moved CI documents from `ci/docs/` to root `docs/`. CR 044 reverses that decision because the CI tool owns its own documentation.

### Tests

- Publish two attempts and check that the second does not change the first branch.
- Check failed attempts, retries and the contents of each run branch.
- Refuse updates to source branches and deletion of a branch whose SHA has changed.
- Check that cleanup keeps recent, protected, active or unverified run branches.
- Check links and the strict HTML build after the document move.

## Progress

Implemented and merged through [PR #42](https://github.com/brainboxemb/exp.2026-019.cbpf-build/pull/42). The document move was later corrected in [CR 044](CR-044-documentation-spec.md).

## Report

- Candidate CI [51005225162](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51005225162) passed.
- DEV CI [51007812304](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51007812304) passed.
- The separate run branches still needed live verification with the trusted MAIN publisher. Local Git tests do not establish hosted publication or its duration.

[Original request](https://github.com/brainboxemb/exp.2026-019.cbpf-build/blob/7ea54462389ce3306c74851a8bb3c7db8f89f1a9/ci/docs/changes/CR-042-storage-and-docs.md)
