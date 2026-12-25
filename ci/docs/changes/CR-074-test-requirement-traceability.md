---
kind: change_request
component: verification
purpose: Improve explicit traceability and test previously unverified module obligations.
id: CR-074
title: Test requirement traceability
status: done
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

- [51805656168](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51805656168), source `7a271737`: 477 pytest cases and four Behave scenarios passed; context generation succeeded. Ruff requested formatting changes in one new test file, corrected in the next commit.
- All 36 module requirements now have direct test links (previously 30). Direct system requirement links increased from 19 to 52 of 79. Of the 27 without direct links, 13 have derived module requirements and 14 do not. This is traceability, not a claim of complete acceptance coverage.
- New tests check fresh recorder output, append-only timestamped events, the fixed command listener ref, MAIN trigger configuration and the configured artifact retention period. Hosted configuration assertions are not live-host verification.
- Existing regression assertions were preserved. One assertion was added to check the revision already present in the job summary. The remaining system gaps require separate targeted review.
