---
kind: change_request
component: verification
purpose: Carry authored pytest requirement links into the actual executed case reports.
id: CR-132
title: Native pytest requirement links
status: done
requirements: [sys07-07, context-07]
---

# CR 132 — Native pytest requirement links

## Plan

- Existing source navigation records authored requirement IDs. The full CR-131 JUnit has 672 pytest cases and zero verifies properties, so the existing optional record_case fixture does not connect native outcomes to those links.
- Share the existing requirement-prefix parser between source indexing and the CI pytest collection hook. Preserve the existing optional explicit scenario identity helper. Do not add a dependency or a second authoring location.
- Add a native JUnit subprocess check covering successful, failed, skipped, setup-error, parameterized and unlinked cases. Extend the existing source-selection assertions using actual linked and unlinked tests.
- Keep existing test outcomes, native filenames and context schema unchanged. Do not add inferred links or mark a requirement passed just because a case names it. Behave retains its existing tags and native reports.
- Qualify the exact candidate and measure how many native pytest cases carry declared links.

## Report

- Baseline DEV `85c8fdf1`, [run 52290972100](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52290972100): 676 cases, 672 pytest, zero verifies properties.
- [Initial run 52294128419](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52294128419): 673 pytest and four Behave cases passed; native JUnit contains 478 verifies properties. Context and Ruff checks passed; Ruff formatting identified one slice spacing correction. Applied the exact formatting correction.
- [Final run 52294405031](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52294405031): 451 unit, 222 integration and four Behave cases (677 total), Ruff and context passed. 478 native pytest cases carry declared requirement IDs (301 unit, 177 integration). [PR #166](https://github.com/brainboxemb/exp.2026-019.cbpf-build/pull/166) merged; verified candidate `fc645fad` and DEV `67193ecb` have identical trees.
