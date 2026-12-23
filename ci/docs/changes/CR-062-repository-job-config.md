---
kind: change_request
component: execution
purpose: "Separate repository-owned job definitions from reusable CI software."
id: CR-062
title: Repository job configuration
status: in-progress
requirements: [sys-14, job-01, job-02]
---

# CR 062 — Repository job configuration

## Plan

- Move the five standard/custom job definitions to root .ci/: pr.yml, dev.yml, main.yml, pr.custom.yml and dev.custom.yml. Preserve their contents and existing owner commands. Native workflows stay in .woodpecker/ and GitHub workflows in .github/.
- Update execution CLI, trusted controller, requirements, operating instructions and test fixture paths. Preserve exact request-file and hash evidence. Accept historical paths when reading retained evidence, not as active job configuration.
- Verify full pytest and Behave, context and documentation generation. Verify ordinary and custom PR selection using the reviewed controller before merge. MAIN promotion remains separate.

## Progress

- Baseline DEV `30fcee343ed025bf224b595f061983ac7d41b725`; package refactoring verified by [51415692386](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51415692386).
- Owner requested root-level repository-specific configuration.

## Report

Pending implementation and verification.
