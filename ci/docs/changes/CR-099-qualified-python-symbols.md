---
kind: change_request
component: context
purpose: Use qualified Python names in requirement links when indexing classes.
id: CR-099
title: Qualified class and method links
status: done
requirements: [context-04, context-05]
---

# CR 099 — Qualified class and method links

## Plan

- Actual doc/pr-126 shows job.py::run and merge/operation.py::check instead of the full class and method. Classes can share method names, so the current bare-name references lose information and can collapse distinct implementations.
- Model the AST of one source file as PythonSource. Use the same qualified names for public symbols and requirement links, including private implementation methods. Keep source record and index schema unchanged; do not import documented code.
- Review test_context.py and the generated index. Add a fixture with two classes containing run(), a nested class, and a private method. Preserve existing source and test index assertions.
- Verify lint, pytest, Behave, context and actual candidate implementation links before DEV merge.

## Report

- [Final run 52069058611](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52069058611), source `972924ee`: 634 tests, Ruff, context and build/output checks passed. [PR #128](https://github.com/brainboxemb/exp.2026-019.cbpf-build/pull/128) merged DEV `03d21eff`. Actual index links contain JobExecution.run, MergeOperation.check/run, BranchInventory.plan and CleanupOperation.run. Initial run needed fixture component and formatting corrections.
