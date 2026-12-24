---
kind: change_request
component: context
purpose: "Define a single source contract for documentation headers and remove duplicated Python module descriptions."
id: CR-067
title: Documentation header contract
status: in-progress
requirements: [context-03, context-04, context-05, context-06]
---

# CR 067 — Documentation header contract

## Plan

- Define a machine-readable API for documentation headers, including field names, types, required fields and applicable file kinds.
- Use that contract in the existing context parser and authored-document validation; keep the existing traceability target checks.
- Make the YAML purpose the sole Python module description. Preserve substantive documentation and use the purpose for CLI help where applicable.
- Distinguish structural validation from documentation quality. Keep module purposes informative, and explain boundaries, inputs, outputs and failures when relevant; do not use text length as a quality test.
- Verify context output, CLI help, all existing tests, lint and documentation. No new runtime dependency or generated schema copy.

## Progress

- Baseline DEV `37105919c3cbc202265b3aff1885b67fe6c6662a`: [51547219472](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51547219472), 387 tests and scenarios passed; Ruff clean.

## Report

Pending verification.
