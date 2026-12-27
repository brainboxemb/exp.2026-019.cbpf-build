---
kind: change_request
component: hosted-publication
purpose: Keep a Pages request tied to its checked run and source.
id: CR-104
title: Pages publication and checked candidate
status: done
requirements: [hosted-publication-03, sys06-11]
---

# CR 104 — Pages publication and checked candidate

## Plan

- PagesPublication represents one requested run, attempt and output directory. PagesCandidate holds the checked source and website request together. Share its staging and final source check between local preparation and hosted publication. Keep the existing function entry points, report format, selection rules and Git leases.
- Review test_hosted_publication.py and test_publication_source.py. Update the mock location to the shared source module, without changing assertions. Add a test of independent candidates and refusal of a changed source. Retain the real local Git tests. No real Pages deployment.
- Update the publication class diagram. Verify lint, pytest, Behave, context and exact candidate evidence.

## Report

- [Run 52072114975](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52072114975), source `284aa245`: 648 tests, Ruff, context and build/output checks passed on the first attempt. [PR #133](https://github.com/brainboxemb/exp.2026-019.cbpf-build/pull/133) merged DEV `0bf780c4`. Existing local Git tests and independent source checks passed. No live Pages deployment.
