---
kind: change_request
component: context
purpose: "Define a single source contract for documentation headers and remove duplicated Python module descriptions."
id: CR-067
title: Documentation header contract
status: done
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

- Added the canonical API at `ci/ci_tools/documentation/header-api.yml`, shared by the parser, authoring guidance and validation. Package it with the CI tool so checkout and wheel execution read the same file. Removed unused scope metadata; retained existing traceability fields. Migrated 76 authored Python module headers; preserved substantive descriptions and updated CLI help consumers. Aligned the existing CR template and test skill with the API.
- First combined candidate [51551128094](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51551128094) at `b44ed3a6`: 402 tests and scenarios passed (392 CI tests, 4 Behave scenarios, 6 consumer tests); context and strict documentation generated; both wheels built, including the canonical header API in the CI wheel. Ruff lint passed, but formatting reported four files. Applied the exact formatting diagnostics. Added template and actual CLI-help regression checks before final verification.

- Second candidate [51551850250](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51551850250): lint passed; one new test needed formatting and authored Markdown validation identified CR-054's nonstandard `completed` status. Its verified merge report confirms completion, so normalize the alias to `done` rather than weaken the contract. All other CI tests passed. No other historical statuses changed.

## Report

- Full candidate [51552196188](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51552196188), revision `47eefe8d3d7fc17be3b597296d955e2bbeaca99f`: 402 CI tests, 4 Behave scenarios and 6 consumer tests passed (412 total). Zero failures, errors or skips. Ruff found no lint violations and all 112 scanned Python files were formatted. Context generated 125 files; strict documentation and both wheels built. The CI wheel contains the canonical header API. Build and context storage succeeded; native execution 22.89 s.
- The final report-only revision requires an exact-head candidate check before merge. No runtime dependency added; existing historical documentation-anchor and pytest warnings are outside this change. Module descriptions were consolidated and complex responsibilities clarified; this is not an exhaustive audit of every individual function docstring.
