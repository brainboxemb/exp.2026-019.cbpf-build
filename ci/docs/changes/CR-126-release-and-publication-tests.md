---
kind: change_request
component: verification
purpose: Test retained release and publication files through the external GitHub CLI boundary.
id: CR-126
title: Release and publication integration tests
status: done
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
- [Initial run 52130547740](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52130547740): all 648 pytest and four Behave cases passed, context passed. Ruff identified formatting in three files; applied the reported formatting.
- Extend the same shared environment to six existing context, failed report, exact recovery and build-attempt cases. Exercise actual artifact ZIP extraction and corruption, current-run job status, distinct retained attempts and real DEV changes. Preserve the existing case coverage and verify the combined candidate.
- [Run 52130962177](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52130962177): 646 pytest cases and four Behave scenarios passed; two local-storage cases failed because the simulated running DEV workflow lacked the trusted controller identity. Ruff and context passed. Model the actual commands ref and write reports/request.json before the manifest, for both local storage and retained recovery.
- Migrate the remaining PR context and PR recovery cases to the same external boundary, including the actual controller request and real topic-branch changes between source checks. Move four isolated publication and target-selection cases to unit tests. No production changes.
- [Final candidate run 52131318987](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52131318987): 432 unit, 216 pytest integration and four Behave cases passed; Ruff and context passed. Candidate `b6eaa117` and DEV squash `db3c49c8` have identical trees. All original JUnit case names and counts were preserved. [PR #160](https://github.com/brainboxemb/exp.2026-019.cbpf-build/pull/160) merged; [DEV context](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52131547085) published.
