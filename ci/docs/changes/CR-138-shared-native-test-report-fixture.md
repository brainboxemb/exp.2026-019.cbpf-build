---
kind: change_request
component: verification
purpose: Make the shared native runner simulation use the actual CI pytest report contract.
id: CR-138
title: Shared native test report fixture
status: done
requirements: [summary-01, summary-06, sys02-06, sys05-04, sys05-21]
---

# CR 138 — Shared native test report fixture

## Plan

- MockWoodpecker currently writes tests/result.xml without a case file, so normal command and Behave integration tests exercise the custom-report category rather than the real CI pytest report. Use tests/ci-unit.xml and a controlled unit case with its file attribute. Match the actual workflow marker path.
- Reuse the same simulator for mixed native case evidence instead of patching the job runner a second time in a command scenario.
- Exercise the unsupported XML encoding regression through real job execution, report creation, artifact partitioning and remote recovery. Preserve the unreadable raw XML and explicit unavailable counts. Do not equate aggregate native exit success or verified file hashes with verified individual test outcomes.
- Preserve all existing test assertions and case identities except the intentional report-path correction. No production, requirements, dependencies or workflow changes.

## Report

- Baseline DEV `e8c029e8`: [CR-136 full run 52301985194](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52301985194), 688 passed. CR-137 documentation candidate [run 52302745424](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52302745424) passed context.
- [Run 52303425732](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52303425732): 685 pytest cases and four Behave scenarios passed; context and lint rules passed. Applied the one reported Ruff formatting correction.
- [Final candidate run 52303760136](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52303760136): 462 unit, 223 integration and four Behave cases (689 total), Ruff and context passed. The unreadable XML recovery case passed; all baseline cases retained. [PR #172](https://github.com/brainboxemb/exp.2026-019.cbpf-build/pull/172) merged; candidate `82d0f4e2` and DEV `da9aec8c` have identical trees.
