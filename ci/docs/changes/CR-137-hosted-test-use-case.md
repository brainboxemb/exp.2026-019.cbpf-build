---
kind: change_request
component: verification
purpose: Verify exact hosted test selection and remove the outdated partial use-case label.
id: CR-137
title: Hosted test use case verification
status: done
requirements: [uc02-02, sys02-03, sys02-08, sys02-09, sys02-10, sys01-13]
---

# CR 137 — Hosted test use case verification

## Verification

- The existing use case uc02-02 requires selecting a committed revision and tests in GitHub Actions, receiving only the selected test results and identifying failures. Its partial label did not identify a remaining implementation gap.
- [Independent integration run 52290532906](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52290532906) ran 221 integration cases; all passed. A separate lint formatting finding was reported and fixed. [Independent unit run 52290834517](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52290834517) ran 451 unit cases, all passed. Neither job selected consumer tests, packages or HTML.
- [Final CR-136 full run 52301985194](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52301985194) ran both CI pytest layers and Behave at the verified candidate. 688 cases passed; lint and context also passed. The failure path was demonstrated in [CR-136 initial run 52301697948](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52301697948): Markdown identified the failed lint workflow even though all test cases passed.
- [DEV run 52302383269](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52302383269) selected exactly `ci/tests/unit/commands/test_request.py::test_optional_reason_does_not_change_selection[dev]` at DEV `daaff5ba4b67500d97bbece792f6b4096fb6765f`. The retained record has verified build and output evidence, only ci-pytest selected, the exact selector and one passing CI unit case. Native JUnit contains exactly that case and its declared requirements commands-08 and sys04-06. The Markdown reports one test and one workflow.
- This verifies the actual hosted use case, not just a local simulation. There is no remaining known gap in that selection contract. Remove the partial label, document the verified parameter selector and keep the existing requirements and tests unchanged.
- The permanent command issue [#63](https://github.com/brainboxemb/exp.2026-019.cbpf-build/issues/63) now includes the correct integration path and the two independent test-layer selectors. No command syntax changed.
- No production code, dependency, workflow or merge-policy change. Context verification for this documentation candidate is recorded in its PR.
