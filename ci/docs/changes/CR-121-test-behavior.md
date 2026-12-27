---
kind: change_request
component: verification
purpose: Remove repository housekeeping assertions from software tests.
id: CR-121
title: Tests must verify software behavior
status: done
requirements: [context-05, context-06, context-07, job-03, sys07-01]
---

# CR 121 — Tests must verify software behavior

## Plan

- Review all 25 CI pytest files and the Behave scenarios for tests of the development environment rather than the software. Begin with the test definitions and intent; inspect suspected cases and their overlapping tests before removing them. The example consumer library has a separate test suite and is not changed here.
- Remove six repository housekeeping tests: mandatory public docstrings, forbidden document filenames, Markdown formatting across the checkout, CLAUDE/AGENTS skill inventory, documentation folder layout, and mandatory authored Python headers. These test authoring conventions, not the header parser or CI operations. Do not recreate them as new scripts or add requirements to justify them. The physical documentation location in sys07-01 will no longer have a dedicated static layout test.
- Remove three self-referential navigation checks that require a particular job implementation symbol, run-record test path, or nonempty purpose on every repository test. The generator must preserve available intent and report missing intent; fixture tests exercise both cases. Keep real-checkout generation, source-derived use-case comparison, header parsing and malformed-input preservation tests.
- Remove the JobExecution.definition identity-only test; actual default, custom, explicit and target request execution remains covered. Remove the arbitrary source-count threshold from the real-checkout smoke test.
- Replace the change-request template test with a standalone sample document testing the parser's status validation. Remove the obsolete CLI-help claim in the header-purpose test while keeping actual multiline and external-source parsing. Keep all existing error cases, real Git integration tests and safety guards.
- Keep workflow YAML checks for security, trigger restrictions, source revision, independent jobs and retention: workflow configuration is executable CI behavior, not an agent file convention. They deserve a separate detailed review of implementation-sensitive assertions. Do not remove protection on the basis of test count.
- Test file comments explain what is exercised and which processes are simulated. No production code, command syntax, requirements or safety policy changes.
- Verify lint, pytest, Behave, context and exact stored candidate evidence. Compare test counts with 654 on CR-120. Review remaining overlap and test bodies before further reductions.

## Report

- [Final candidate run 52100129849](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52100129849): 644 passed (633 pytest, 11 Behave); Ruff, context and stored output checks passed. First run passed all 644 tests but required one unused import removal. [PR #152](https://github.com/brainboxemb/exp.2026-019.cbpf-build/pull/152) merged DEV `24b95ba8`. No production code changes. Static authoring conventions are no longer checked by software tests; actual workflow configuration and generator behavior remain covered.
