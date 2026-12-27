---
kind: change_request
component: context
purpose: Report malformed navigation manifests as validation failures and preserve prior navigation.
id: CR-091
title: Context manifest validation
status: done
requirements: [context-03, sys07-04, sys07-05, sys07-06]
---

# CR 091 — Context manifest validation

## Plan

- Quality plan #104 (Q08/Q12). In DEV 6ed7df33, a malformed YAML manifest raises a YAML parser exception instead of the expected storage validation error. A non-mapping previous manifest may raise AttributeError. The local generator also assumes the previous manifest is a mapping.
- Treat malformed/non-mapping manifests as normal validation failures at the reader. Retain the previous local output or stored doc ref, report the failure and preserve normal build storage. Keep all supported existing context formats and lazy YAML imports in hosted storage.
- Exercise actual schema-5 context generation from a temporary Git checkout and direct hosted storage into a local bare Git repository. Then attempt invalid replacements with matching artifact checksums and verify failed storage reports and an unchanged doc ref. Simulate native run identity and transport, not generator or Git snapshot behavior. Extend the existing local ownership test. No new output or feature.
- Execute source verification plus context. Record the actual evidence on the PR.

## Report

- [Run 52062208939](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52062208939), source `d81f4131`: 575 native cases, Ruff, context and build/output evidence passed. [PR #117](https://github.com/brainboxemb/exp.2026-019.cbpf-build/pull/117) merged DEV `ed140ac0`. Verified actual schema-5 context generation and preservation of the previous Git doc ref on invalid replacements. The generated index directly links uc03-07 to the new integration test.
