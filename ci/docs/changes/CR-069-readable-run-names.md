---
kind: change_request
component: ci
purpose: Make Actions run titles readable without using presentation text as source identity.
id: CR-069
title: Readable CI run names
status: in-progress
requirements: [sys-22, hosted-publication-05]
---

# CR 069 — Readable CI run names

## Plan

- Define the user-facing title contract once in sys-22. Update the existing source-identity requirement, not a second naming requirement.
- Render build titles in the native CI workflow and command titles in the stable listener.
- Retain the validated request in the existing report group; read it locally for normal storage and from the exact retained attempt for recovery. Keep compatibility for earlier titles.
- Verify title generation, exact request identity, failure handling and existing storage/recovery paths. Activate the controller after the candidate passes; MAIN listener changes take effect on normal MAIN promotion.

## Report

Pending verification.
