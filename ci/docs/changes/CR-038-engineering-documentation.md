---
kind: change_request
component: ci
purpose: "Link named build targets to their requirements, code and tests."
id: CR-038
title: Link named build targets to requirements and tests
status: done
---

# CR 038 — Link named build targets to requirements and tests

## Plan

### Why

An agent changing a build target needs to know which behavior is required, where it is implemented and which test checks it. Those links were not available in one place.

### What changes

- Describe the requirements for named build targets in Markdown and give each requirement an ID.
- Add those IDs to the Python functions and tests that implement and check them.
- Use the existing `record_case` fixture to include test intent and requirement IDs in JUnit results.
- Extend the existing YAML index to find these links.
- Copy the five task skills from EXP-020 and adapt the commands and paths to this repository. At this point AGENTS.md is the main instruction file.

Start with named targets, not the entire CI tool. Keep the existing build behavior and test expectations.

### Tests

Check that a named-target requirement leads to its implementation and test. Read the actual JUnit result to establish whether the test passed. Run the existing full CI and strict documentation build.

## Progress

Implemented and merged through [PR #38](https://github.com/brainboxemb/exp.2026-019.cbpf-build/pull/38).

## Report

- Candidate CI [50999543371](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/50999543371) passed.
- DEV CI [50999709111](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/50999709111) passed.
- A later publication run rejected the new generated README. PR #39 fixed the allowed file list. The successful candidate for CR 038 did not prove that publication worked.

Later changes: [CR 043](CR-043-claude-skills.md) makes CLAUDE.md the main instruction file. [CR 044](CR-044-documentation-spec.md) replaces Markdown requirements with YAML.

[Original request](https://github.com/brainboxemb/exp.2026-019.cbpf-build/blob/7ea54462389ce3306c74851a8bb3c7db8f89f1a9/ci/docs/changes/CR-038-engineering-documentation.md)
