---
kind: change_request
component: merge
purpose: Verify the complete merge use case and make its test evidence directly navigable.
id: CR-088
title: Merge use-case verification
status: in-progress
requirements: [sys03-01, sys03-02, sys03-05, merge-01, context-02]
---

# CR 088 — Merge use-case verification

## Plan

- Quality plan #104 (Q07/Q10/Q12). Use case uc03-02 describes apply, check-only and refusal. Existing Behave scenarios cover apply and stale evidence refusal but are only linked to requirements; add the missing check-only path and directly link all three to the use case.
- Preserve the existing merge policy, including selected-work qualification. Link the already implemented return of the merge SHA to sys03-05 through merge-01. The scenario invokes the real command authorization, dispatcher and merge component, with GitHub calls simulated.
- Verify direct scenario links in the existing isolated product-local index fixture, including that another product with the same use-case ID receives no link. No production changes or live repository mutations in tests.
- Run source verification and context. Inspect the generated use-case entry for the three real scenario links.

## Report

- Verification pending.
