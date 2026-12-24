---
kind: change_request
component: ci
purpose: Define actor goals without repeating rules or implementation details.
id: CR-070
title: Concise use cases
status: done
requirements: [context-02, sys-01, sys-02, sys-09, sys-16]
---

# CR 070 — Concise use cases

## Plan

- Describe local and hosted execution and testing as separate actor goals; consolidate test selection variants.
- Consolidate PR and DEV job execution. Describe MAIN promotion as an existing actor goal.
- Retain surviving IDs; redirect references from retired cases. Never reuse their numbers.
- Keep rules in the existing system requirements and design in architecture. Keep cleanup selection automatic but deletion explicit; preview is available and does not change branches.
- Update the existing use-case skill and parser for concise goal records. Preserve readability of older step-based documents.
- Verify navigation links and the existing behavior; do not change runtime merge or cleanup policy.

- Keep only system requirement groups in `requirements/`; move component requirements beside their design in `design/`. Update source links and preserve individual generated requirement records. Simplify the architecture overview; describe the actual owner-authorized single runner, explicit PR/DEV jobs and full MAIN promotion.

- Keep generated use-case records as navigation only: one source link, case IDs and titles, requirement IDs and declared test locations. Do not copy definitions or repeat the same relationships as raw references.

- Simplify all generated context to seven flat YAML files. Derive product names from existing pyproject.toml metadata; preserve product-local IDs, declared links and validation. Support earlier retained context schemas when recovering old results.

## Report

The first candidate [51643942556](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51643942556) passed 453 Pytest tests, four Behave scenarios, Ruff, context and documentation. The next candidate [51644244770](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51644244770) passed 457 tests and scenarios. The final layout moves component requirements to design, not a second requirements hierarchy; the layout and corrected links passed 457 tests and scenarios, Ruff, context and documentation in [51645862142](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51645862142). Final candidate [51648297551](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51648297551): 459 tests and scenarios passed; lint, format, context and documentation passed. Context: seven files, 44,042 bytes. [PR #89](https://github.com/brainboxemb/exp.2026-019.cbpf-build/pull/89) merged to DEV at `0969716e19873a7da4d2d61159b44b54174d85c8`. The separate DEV context publication is not yet verified.
