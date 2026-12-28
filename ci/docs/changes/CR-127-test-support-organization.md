---
kind: change_request
component: verification
purpose: Organize hosted integration tests and isolate the two external simulators.
id: CR-127
title: Test support organization
status: done
requirements: [sys02-04, sys02-06]
---

# CR 127 — Test support organization

## Plan

- Split hosted publication scenarios by Pages, build storage, context storage, recovery and workflow configuration. Preserve parameterization, assertions and requirement IDs. Keep the final failed-push check in a real local repository.
- Extract shared retained-run and controller-request setup into hosted_runs.py. Use real Git via MockCI rather than another Git helper.
- Separate GitHub CLI and artifact simulation from Woodpecker output simulation using composition. Keep MockCI responsible for isolated environment setup and public CLI invocation, with its existing fixture methods available to pytest and Behave.
- Update current test instructions and close CR-126 with its verified result. No production, requirements, dependencies or workflow changes.
- Qualify the exact candidate using ci-lint, ci-pytest, ci-behave and context. Compare JUnit case names and counts with the baseline.

## Report

- Baseline DEV `db3c49c8`: [run 52131318987](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52131318987), 432 unit, 216 pytest integration and four Behave cases passed.
- [Run 52132235118](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52132235118): all 648 pytest cases and four Behave scenarios passed; context and lint rules passed. Applied the two reported Ruff formatting changes without changing assertions.
- [Final candidate run 52132467926](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52132467926): 432 unit, 216 pytest integration and four Behave cases passed; Ruff and context passed. Candidate `e9246b56` and DEV squash `09da722c` have identical trees. [PR #161](https://github.com/brainboxemb/exp.2026-019.cbpf-build/pull/161) merged; [DEV context](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52132687158) published.
