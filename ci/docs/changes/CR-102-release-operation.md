---
kind: change_request
component: release
purpose: Keep a release request and verified staged assets in objects.
id: CR-102
title: Release operation and prepared assets
status: done
requirements: [hosted-publication-04, hosted-publication-08]
---

# CR 102 — Release operation and prepared assets

## Plan

- ReleaseOperation owns one exact MAIN attempt, revision, version and draft mode. Separate downloading, staging and creating a draft. PreparedRelease holds the verified wheel inventory and staging directory; derive the asset paths from that directory.
- Keep existing release(), CLI, verification helpers, report fields and all eligibility checks. Preserve the combined historical artifact reader until MAIN no longer needs it. No actual release, tag creation or public publication in tests.
- Review test_release.py and remote release tests. Preserve every assertion; add a test of independent prepare and draft objects. Update the publication class diagram and verify full source tests, Ruff and context before DEV merge.

## Report

- [Final run 52070905516](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52070905516), source `3c0e72c9`: 638 tests, Ruff, context and build/output checks passed. [PR #131](https://github.com/brainboxemb/exp.2026-019.cbpf-build/pull/131) merged DEV `ba77e19a`. Initial run passed the tests and required one formatting correction. No actual release or tag created.
