---
kind: change_request
component: hosted-storage
purpose: Keep a checked build attempt's source, result and target together.
id: CR-100
title: Build attempt and storage objects
status: done
requirements: [commands-04, hosted-publication-01, hosted-publication-02, hosted-publication-04, hosted-publication-05, hosted-publication-06]
---

# CR 100 — Build attempt and storage objects

## Plan

- Replace the three-value prepare_attempt return and separate require_complete function with BuildAttempt.read(), require_complete() and verify_target(). Keep the source, native run, compact record and checked target together. Both storage and Pages use this object.
- BuildStorage represents one requested run and attempt, source path, mode and output. Use StorageMode to distinguish normal storage from exact recovery. Move context updating into the class. Keep the existing store_run command entry point, report fields, check order, local and downloaded report handling, and Git leases. No new compatibility branch, dependency or feature.
- Review test_hosted_publication.py, run-record tests and remote storage tests. Preserve every existing assertion, including real local Git and independent Pages storage. Add a direct test for two prepared attempts and refusal of a stale source on recheck.
- Update the existing publication architecture with the class diagram. Run lint, pytest, Behave and context. Verify the exact candidate before DEV merge.

## Report

- [PR run 52069432923](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52069432923) passed 635 tests, Ruff, context and build/output checks. [PR #129](https://github.com/brainboxemb/exp.2026-019.cbpf-build/pull/129) merged DEV `b6a9a8e0`. The reviewed tree was activated on commands `ee0f9eee`. [Integrated DEV run 52069670873](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52069670873) passed the same 635 tests and all checks with the exact source and controller.
