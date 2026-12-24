---
kind: change_request
component: ci
purpose: Make Actions run titles readable without using presentation text as source identity.
id: CR-069
title: Readable CI run names
status: done
requirements: [sys-22, hosted-publication-05, context-02]
---

# CR 069 — Readable CI run names

## Plan

- Define the user-facing title contract once in sys-22. Update the existing source-identity requirement, not a second naming requirement.
- Render build titles in the native CI workflow and command titles in the stable listener.
- Retain the validated request in the existing report group; read it locally for normal storage and from the exact retained attempt for recovery. Keep compatibility for earlier titles.
- Verify title generation, exact request identity, failure handling and existing storage/recovery paths. Activate the controller after the candidate passes; MAIN listener changes take effect on normal MAIN promotion.

- Group existing system requirements by function, using the same numbered-file convention as use cases and preserving their IDs. Keep one authored definition per requirement, update the existing context parser and group links, and verify traceability. No additional system requirements for this reorganization.

## Report

[PR #88](https://github.com/brainboxemb/exp.2026-019.cbpf-build/pull/88) merged to DEV at `21f01a592984f9e640ff058eafc271fbff95f3a4`. Candidate [51642051570](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51642051570): 455 passing tests and scenarios; Ruff, context and documentation passed.

Activated controller `104c4a16a2a70ef14051a52d941c6e47130bc82b`. [Integrated DEV run 51644304629](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51644304629) displayed **CI — DEV — ci-lint ci-pytest ci-behave context docs**, passed all 455 tests and scenarios and stored the verified source identity in reports/request.json. The stable MAIN listener title changes on normal MAIN promotion; MAIN has not been promoted.
