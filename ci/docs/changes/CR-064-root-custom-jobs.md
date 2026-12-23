---
kind: change_request
component: execution
purpose: "Keep standard job defaults separate from explicitly edited custom jobs."
id: CR-064
title: Root custom job files
status: done
requirements: [sys-14, job-01, job-02]
---

# CR 064 — Root custom job files

## Plan

- Keep .ci/pr.yml, .ci/dev.yml and .ci/main.yml unchanged. Move the two custom jobs without content changes to job.pr.yml and job.dev.yml in the root.
- Update active job selection, workflow routing, requirements, instructions and tests. Retain the former paths only in historical evidence validation. Keep all owner commands and explicit selection behavior unchanged.
- Verify the full existing test suite and documentation, then verify the actual custom PR request using the reviewed controller.

## Progress

- Baseline DEV c2c0bb09f9d554d6fbc3f9c4c105517cf41a707f; [51420826322](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51420826322) passed 386 tests and scenarios. Owner clarified that only standard jobs belong in .ci/.

## Report

- [51427528478](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51427528478): 386 tests and scenarios passed, context and HTML generated.
- [51428876885](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51428876885): 386 tests and scenarios passed using job.pr.yml; exact request path and output verified.
- PR #78 merged to DEV at c7b7decb9bc632fb97789cabb0f4a33e7f9e06ec. All five job file blobs remained unchanged.
