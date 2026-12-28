---
kind: change_request
component: verification
purpose: Check independent test selection and exercise the complete simulated Pages command handoff.
id: CR-131
title: Functional verification and use case audit
status: done
requirements: [sys02-01, sys02-04, sys02-07, sys06-11, sys05-21, hosted-publication-03, hosted-publication-04]
---

# CR 131 — Functional verification and use case audit

## Plan

- Check native collection of the full CI suite and both individual layers. Require the exact disjoint union of unit and integration test cases, and check the recorded suite counts of actual selected subprocess tests.
- Extend the existing Pages integration scenario through the public owner command and trusted hosted CLI, using the actual dispatched inputs, retained ZIPs, real local Git and publisher commit. Test missing or corrupt site output and untrusted events without modifying existing refs or allowing deployment.
- Review generated requirement and use case links. Link existing cases where they actually exercise the source, MAIN job, report and timing behavior. Do not equate mocked GitHub with live deployment or manual command activation.
- Preserve workflow defaults and production code. Qualify independent native unit and integration selections, then full verification on the exact candidate.

## Coverage audit

- Baseline [DEV navigation](https://github.com/brainboxemb/exp.2026-019.cbpf-build/tree/doc/dev) for CR-129: 87 system requirements, 43 module requirements and 13 use cases. 80 system requirements have direct test links; the other seven have linked and tested derived module requirements. All 43 module requirements have declared test links. This measures traceability, not completeness of assertions or execution.
- Direct command scenarios cover requested jobs, merge, cleanup, promotion and context. MAIN job and result reading already have real application tests; add explicit use-case links.
- The previous Pages tests called the component directly. Exercise the dispatch-to-publication handoff and failed deployment gate rather than duplicate the successful component test.
- Command activation is a manual protected-ref operation. The fixed listener ref and recorded handler revision are tested; a live activation is outside this test change. Hosted deployment is simulated, not performed.
- Keep Behave refusal/direct job scenarios separate from successful command pytest cases. Existing lower-level tests cover specific branches and validation independently of CLI behavior.

## Report

- Baseline DEV `4dd06d03`: [run 52289682976](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52289682976), 672 cases passed.
- [Independent integration run 52290532906](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52290532906): 221 integration cases passed, with only ci-integration counts reported. Ruff identified one formatting change; corrected it and tightened the collection check to reject unexpected source paths rather than filtering them out.
- [Independent unit run 52290834517](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52290834517): 451 unit cases and Ruff passed; the report contains only the CI unit suite.
- [Final candidate run 52290972100](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52290972100): 451 unit, 221 integration and four Behave cases (676 total), Ruff and context passed. All baseline cases retained; four new Pages refusal cases passed. [PR #165](https://github.com/brainboxemb/exp.2026-019.cbpf-build/pull/165) merged with identical tree at DEV `85c8fdf1`. [DEV navigation run 52291325345](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52291325345) published the matching revision.
