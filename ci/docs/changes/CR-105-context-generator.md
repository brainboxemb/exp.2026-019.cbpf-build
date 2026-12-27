---
kind: change_request
component: context
purpose: Keep each checkout and its navigation index separate.
id: CR-105
title: Context generator and index objects
status: in-progress
requirements: [context-01, context-02, context-03, context-04, context-05, context-07]
---

# CR 105 — Context generator and index objects

## Plan

- ContextGenerator holds the working tree and output directory. ContextIndex groups the loaded source records and writes the eight YAML files. Remove the intermediate _build_index and _write_index functions. Do not modify source records while adding declared test links.
- Keep the existing CLI and generate() entry point, schema, output paths and replacement rules. Re-read the checkout on every invocation; do not cache results across changes. Keep stateless formatting functions as functions.
- Review test_context.py and context storage tests. Execute the full suite without changing assertions. Add a test of two actual Git working trees and regeneration through the same instance. Verify lint, pytest, Behave, context and actual candidate manifest. Update the existing class diagram.

## Report

- Verification pending.
