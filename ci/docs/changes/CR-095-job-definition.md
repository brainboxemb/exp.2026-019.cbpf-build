---
kind: change_request
component: job
purpose: Separate current job definitions from historical report filenames.
id: CR-095
title: Job definitions and recorded filenames
status: done
requirements: [job-01, job-03, hosted-publication-04]
---

# CR 095 — Job definitions and recorded filenames

## Plan

- The owner identified the list of twelve current and historical filenames in storage/run_history.py. A second problem is duplicated current filenames in JobExecution and argparse. Use one JobDefinition enumeration for the five executable choices. Preserve the existing CLI and job report format.
- A stored job report records the original filename; storage does not read or execute that file. Validate this field as a relative YAML filename without traversal instead of maintaining a list of obsolete names. This deliberately accepts a well-formed historical filename even if it is not known to the current tool. Do not change the SHA, native outcome, manifest or current source checks. Unknown or old job definitions are still rejected for execution.
- Add tests for current definitions, refusal of obsolete or unknown executable requests, historical report filenames without corresponding files, and malformed metadata. Keep all existing tests. No new configuration, schema or dependency.
- Update the existing class diagram, publication explanation and coding standard. Run full source verification and context before merging.

## Report

- [Final run 52066507162](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52066507162), source `ab311c3b`: 609 tests, Ruff, context and build/output checks passed. [PR #124](https://github.com/brainboxemb/exp.2026-019.cbpf-build/pull/124) merged DEV `ab06a479`. Initial run passed the tests and required one formatting correction.
