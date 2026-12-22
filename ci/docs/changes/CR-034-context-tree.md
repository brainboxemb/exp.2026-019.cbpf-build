---
kind: change_request
component: reporting
purpose: "Add an index for finding code and documentation without a checkout."
id: CR-034
title: Find code and documentation without a checkout
status: done
---

# CR 034 — Find code and documentation without a checkout

## Plan

### Why

An agent must be able to find the right Python file, requirement or test without reading the whole repository. An agent using GitHub must also be able to do this without a local checkout.

### What changes

- Add `python -m ci context`. It reads Python and Markdown and writes small YAML files to `build/context/`.
- Add a directory index and one record per source file. Each record points to the original source. Links show which documents, code and tests belong together.
- Publish the index to `doc/dev` and `doc/main`. Record the exact source commit so an agent can open the matching source.
- In this original change, also copy Markdown into the published index. CR 041 removes those copies later.

Do not change the software build or test results.

### Tests

Check that the index contains the correct paths and links, updates after edits and deletions, and leaves the previous index intact when a source file is invalid. Check that publication writes to the correct branch and rejects stale or damaged output.

## Progress

- [PR #35](https://github.com/brainboxemb/exp.2026-019.cbpf-build/pull/35) adds local index generation.
- [PR #36](https://github.com/brainboxemb/exp.2026-019.cbpf-build/pull/36) adds publication of the index.
- [PR #37](https://github.com/brainboxemb/exp.2026-019.cbpf-build/pull/37) promotes both changes to MAIN.

## Report

| Check | Local index | Publication |
| --- | --- | --- |
| Candidate CI | [50872547074](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/50872547074) — passed | [50875019381](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/50875019381) — passed |
| DEV CI | [50873325592](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/50873325592) — passed | [50875135829](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/50875135829) — passed |

Later change: [CR 041](CR-041-independent-context.md) removes copied Markdown and adds a context-only CI target.

[Original request](https://github.com/brainboxemb/exp.2026-019.cbpf-build/blob/7ea54462389ce3306c74851a8bb3c7db8f89f1a9/ci/docs/changes/CR-034-context-tree.md)
