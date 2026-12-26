---
kind: change_request
component: hosted-storage
purpose: Apply the same observed job outcome validation to local and recovered build evidence.
id: CR-087
title: Consistent attempt outcome validation
status: in-progress
requirements: [hosted-publication-04, hosted-publication-05, sys05-04, sys07-05]
---

# CR 087 — Consistent attempt outcome validation

## Plan

- Quality plan #104 (Q04/Q12). In DEV 5ff403f5, local storage checks job exit against execution outcome, while recovered artifacts skip that check. A contradictory report can therefore be marked verified during recovery.
- Move the check to shared native job record validation. Keep the actual observed execution step outcome separate from the fallback native job conclusion in the in-memory producer. Do not persist a new schema field. Reject contradictions with observed execution or a successful native conclusion. Preserve old failed-run fallback evidence when a distinct execution outcome is not available.
- Extend existing attempt tests and actual local-Git PR context storage cases for both local and downloaded report paths. Retain the native conclusion, mark inconsistent evidence invalid and never replace navigation output from invalid evidence. Preserve legitimate failure, legacy readers and exact recovery rules.
- Run full source verification and context; no real website deployment or MAIN promotion.

## Report

- Verification pending.
