---
name: software-change
description: Implement a requested behavior change, defect fix or refactoring and verify its result in EXP-019. Use when changing executable code.
metadata:
  author: brainboxemb
  version: "0.1.0"
  source: brainboxemb/exp.2026-019.cbpf-build
  adapted_from: brainboxemb/exp.2026-020.python-project
---

# software-change

Provisional: not yet evaluated on independent agent runs.

- Read the relevant source record and follow its requirements, design and test links using the navigation in AGENTS.md. Search the affected symbol and requirement IDs in source and tests, including indirect callers. Do not treat filename matches as complete impact.
- Read `ci/docs/architecture.md` before changing module boundaries, shared invariants or public interfaces. Keep planning separate from I/O.
- Before implementation, record the intended behavior, affected contracts and tests to review, execute and change in the change request. Use write-document for contract changes and write-test for test changes. Keep actual execution evidence in the PR review.
- Never change a test expectation to make a run pass if its contract has not changed. Update the existing verification specification and owning API documentation when the behavior changes.
- Use the exact commands in AGENTS.md for focused and full checks, or the hosted CI when using the connector. Do not add a separate verification framework or bypass selected regression checks.
- Report the exact candidate and integrated revisions, run IDs, changed tests, observed results and unresolved risks.
