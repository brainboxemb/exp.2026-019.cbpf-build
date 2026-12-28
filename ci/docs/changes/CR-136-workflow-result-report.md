---
kind: change_request
component: summary
purpose: Display recorded individual workflow outcomes in the existing Markdown build report.
id: CR-136
title: Workflow result report
status: done
requirements: [summary-01, job-05, sys05-03, sys05-04, sys05-05]
---

# CR 136 — Workflow result report

## Plan

- CR-135 run 52300472035 failed only Ruff formatting while all 680 native tests passed. The job record identified the failed ci-lint workflow; the Markdown report only displayed the combined exit and test counts. Show the recorded workflow results so the report explains this distinction.
- Reuse the existing workflow marker validation. Render observed exits, missing markers, started workflows without a final exit and invalid evidence honestly. Label output paths as declared, not verified files. Keep aggregate job and suite counts unchanged.
- Verify mixed outcomes, older reports and invalid evidence in unit tests. Strengthen existing successful and failed dispatched job integration assertions rather than duplicating command tests.
- No changes to workflow selection, report JSON, marker format, dependencies or merge policy. Clarify the existing summary module requirement and operations guide.
- Close CR-135 and qualify the exact candidate.

## Report

- Baseline DEV `a04295bb`: [run 52300784457](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52300784457), all 680 cases passed.
- [Run 52301697948](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52301697948): 684 pytest and four Behave cases passed; context and lint rules passed. The retained Markdown correctly identifies ci-lint as failed while the other three workflows passed and all 688 tests passed. Applied the one reported Ruff formatting correction.
- [Final candidate run 52301985194](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52301985194): 462 unit, 222 integration and four Behave cases (688 total), Ruff and context passed. Eight new cases passed; all baseline cases retained. Markdown rows match the actual stored workflow exits. [PR #170](https://github.com/brainboxemb/exp.2026-019.cbpf-build/pull/170) merged; candidate `db6a921c` and DEV `daaff5ba` have identical trees.
