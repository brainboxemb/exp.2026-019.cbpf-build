---
kind: change_request
component: ci
purpose: Split system obligations into individually verifiable requirements with group-local IDs.
id: CR-071
title: Grouped system requirements
status: in-progress
requirements: [context-02, context-04]
---

# CR 071 — Grouped system requirements

## Plan

- Preserve the seven functional groups. Split compound system requirements and use the group prefix in each ID (e.g. sys06-02).
- Keep implementation choices in the existing design. Do not change execution, merge, storage or publication behavior.
- Update current module parents, test declarations, workflow comments and authoring instructions. Permit multiple system parents when a module requirement covers several obligations.
- Validate group prefixes, parent references and separate system/module navigation output. Preserve legacy ungrouped system.yml input.
- Verify Ruff, pytest and context; no HTML generation or packaging.

## Progress

- The change document was recorded after the initial implementation. The source requirements now have 63 entries instead of 21. The 32 module requirements retain their IDs and wording; their parent links are updated.
- Historical CR records retain the IDs in use at their original revisions.

## ID migration

| Earlier ID | Replacement IDs |
| --- | --- |
| sys-01 | sys01-01, sys01-09 |
| sys-02 | sys06-01–04 |
| sys-03 | sys07-01–02 |
| sys-04 | sys01-02 |
| sys-05 | sys02-01, sys02-05–06 |
| sys-06 | sys02-02, sys02-05–07 |
| sys-07 | sys01-03 |
| sys-08 | sys05-01–04, sys06-11, sys07-03 |
| sys-09 | sys05-05–08 |
| sys-11 | sys02-03, sys02-08–10 |
| sys-12 | sys02-04–06 |
| sys-13 | sys01-04 |
| sys-14 | sys01-05–09 |
| sys-15 | sys04-01–03 |
| sys-16 | sys03-01–05 |
| sys-17 | sys01-10 |
| sys-18 | sys04-04–05 |
| sys-19 | sys03-06–08 |
| sys-20 | sys03-09–11 |
| sys-21 | sys06-05–10 |
| sys-22 | sys05-09–13 |

- Reviewed every system group for plain English, clear conditions and correct actor goals. Added use cases for the manual MAIN job, navigation and website publication. Verified the MAIN triggers and 30-day artifact setting against existing workflow definitions. Appended new IDs for independent obligations; existing candidate IDs were retained. No CI runtime changes.

## Report

Candidate `24717f73` ([run 51749596814](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51749596814)): 460 pytest tests passed; the eight-file context index was generated successfully. Ruff lint passed; formatting required two corrections, applied in the subsequent commit. Final verification must match the merged candidate. Splitting requirements does not itself establish additional test coverage.
