---
kind: change_request
component: verification
purpose: Improve explicit traceability and test previously unverified module obligations.
id: CR-074
title: Test requirement traceability
status: in-progress
requirements: [context-07, commands-01, hosted-01, hosted-publication-07, hosted-publication-08, recorder-01, summary-01]
---

# CR 074 — Test requirement traceability

## Plan

- Review existing assertions before declaring requirement links; do not infer coverage from a file name or passing test count.
- Permit multiple explicit test links and scenario tags in the existing index without adding files.
- Cover the six module requirements without direct test links. Reuse existing behavioral tests and add tests where a real gap exists.
- Keep existing system links and all existing regression assertions. Add relevant source/configuration checks for hosted behavior; configuration checks do not replace live GitHub evidence.
- Verify the source tests, Behave, Ruff and the generated index. No HTML or package build.

## Report

- Verification pending.
