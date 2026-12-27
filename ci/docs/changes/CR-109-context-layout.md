---
kind: change_request
component: context
purpose: Define the navigation layout once and keep older file rules at the read boundary.
id: CR-109
title: Shared navigation layout
status: in-progress
requirements: [context-03, hosted-publication-06]
---

# CR 109 — Shared navigation layout

## Plan

- ContextLayout defines the section names and manifest/catalog files for a schema version. The current generator and retained index reader use the same current layout. Move the historical path rules for versions 1–4 out of snapshot mutation. Keep the existing eight-file output and original compatibility rules.
- Read existing manifest filenames through one helper. Use the same current manifest name in cleanup without introducing a YAML dependency in the command listener. Reject non-integer schema versions rather than accepting a float or boolean equal to an integer.
- Review test_context.py, test_snapshot_content.py, hosted storage and cleanup tests. Keep all existing assertions; extend the flat-index test to reject a floating-point schema version and preserve the published files. Verify lint, pytest, Behave, context and the exact generated candidate index.

## Report

- Verification pending.
