---
kind: change_request
component: ci
purpose: "Organize Python modules by functional responsibility."
id: CR-061
title: Functional packages
status: done
requirements: [sys-01, sys-02, sys-03, sys-08, sys-19]
---

# CR 061 — Functional packages

## Plan

- Replace generic adapters and planning packages with functional packages: execution, repository, storage, publication, documentation and reporting. Keep commands and CLI.
- Group cohesive multi-file responsibilities in subpackages: repository/cleanup, storage/snapshot and publication/release. Keep single-file responsibilities as modules.
- Move code without changing behavior or native commands, update imports, documentation and test references. Do not retain forwarding modules or introduce new layers. Keep test selection paths stable.
- Review all import callers, typed software paths and documentation examples. Run existing full pytest and Behave; generate context and HTML on the candidate. Verify trusted controller activation separately.

## Progress

- Baseline DEV `b2f37764c1927746f845e3361a6a09787e34a922`: [51366361788](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51366361788) successful integrated verification. Architecture updated before moving code.

- Initial package relocation passed all 367 tests and generated PR context and HTML in [51413425662](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51413425662). Removed storage's dependency on publication by moving shared evidence reading into storage/evidence.py and separating Pages, build and context snapshot assembly.

- Grouped the independent multi-module merge and Pages operations in subpackages and declared direct software links in their existing test modules. GitHub transport now contains only gh_json. No test assertions changed.

## Report

- [51415692386](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51415692386): 363 pytest and 4 Behave passed; context and HTML generated; verified PR storage. Activated reviewed controller at e1ab6f1fbb7444e555d64921a82e568a1dc088f3; merged PR #75 to DEV at 30fcee343ed025bf224b595f061983ac7d41b725.
- [51414994296](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51414994296): intermediate storage/publication split passed the full suite. Integrated DEV verification requested. MAIN promotion is independent.
