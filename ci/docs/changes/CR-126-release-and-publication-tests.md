---
kind: change_request
component: verification
purpose: Test retained release and publication files through the external GitHub CLI boundary.
id: CR-126
title: Release and publication integration tests
status: in-progress
requirements: [sys02-04, sys02-06, sys06-01, sys06-11, sys06-12, hosted-publication-04]
---

# CR 126 — Release and publication integration tests

## Plan

- Use the shared mock CI environment for the existing release integration tests. Simulate exact GitHub API calls, old combined artifact downloads and split ZIP downloads. Run the actual artifact lookup, extraction, staging and report code.
- Use actual local Git tags in release draft scenarios; preserve annotated and lightweight tag checks, version refusal, old MAIN job names and prepare/draft isolation.
- Move the nine isolated release run/tag validation cases to unit tests. Preserve the existing case names and assertions.
- Run the permanent storage and independent Pages scenarios, including a failed run without artifacts, through the real run lookup, artifact downloads, source checks and Git snapshot operations. Check transfer order, retained content and unchanged source refs.
- Do not change production code, requirements, dependencies or workflows. Qualify the exact candidate using ci-lint, ci-pytest, ci-behave and context.

## Report

- Baseline DEV `d87dedde`: [run 52129359607](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52129359607), 648 pytest and four Behave cases passed.
- Verification pending.
