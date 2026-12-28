---
kind: change_request
component: verification
purpose: Identify the Python modules exercised directly by existing unit tests.
id: CR-133
title: Unit test navigation
status: done
requirements: [context-05, sys07-03]
---

# CR 133 — Unit test navigation

## Plan

- Review all 29 unit test modules listed in the DEV navigation index. Seven have no declared software target. Check their actual imports and assertions before adding the existing tests header field.
- Link application, header parsing, hosted timing, summary, artifact download, manifest and partition tests to the modules they exercise. Keep these links distinct from explicit requirement IDs. Do not infer requirement coverage from filenames.
- Close CR-132 with its verified native JUnit results.
- Run lint and context generation. Check all unit test modules have direct software targets in the generated index and that each new target has the reverse tested_by link.
- No changes to executable statements, test assertions, requirements, dependencies or workflows.

## Report

- Baseline DEV `67193ecb`: [run 52294405031](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52294405031), 677 passed.
- [Run 52295307961](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52295307961): Ruff and context passed. All 29 unit test modules have direct software targets; all 44 declared module links have reverse references. [PR #167](https://github.com/brainboxemb/exp.2026-019.cbpf-build/pull/167) merged; verified candidate `50af3b34` and DEV `8083a349` have identical trees.
