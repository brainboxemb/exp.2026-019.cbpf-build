---
kind: change_request
component: job
purpose: "Independent standard and explicitly customized PR and DEV jobs."
id: CR-054
title: Target-specific job selection
status: completed
requirements: [sys-14, job-01, job-03, commands-05]
---

# CR 054 — Target-specific job selection

## Plan

- Standard PR, DEV and MAIN requests use ci/jobs/pr.yml, ci/jobs/dev.yml and ci/jobs/main.yml. Explicit custom PR and DEV requests select job.pr.yml and job.dev.yml. MAIN custom is rejected.
- Keep the existing workflow selections initially: PR and DEV use the existing source-only pytest and Behave baseline; MAIN retains full verification. Seed both custom files with the existing source-only request. No inheritance or automatic rewrites.
- Keep exact SHA and PR validation, read-only CI, explicit merge policy and independent command activation. Record the exact selected file and hash. A custom job is not evidence that the standard job ran.
- Test command grammar, dispatch arguments, workflow selection, absent custom file, local adapter and current publication compatibility with old retained attempts. Run source suite on exact PR candidate.
- This change is separate from CR-053 build-target storage. It does not activate or complete that migration.

## Progress

- Baseline DEV `60c9adf95f134a0f636f1ad70ef3790313fbd9b5`: [51157432230](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51157432230), 298 pytest and 4 Behave scenarios passed.
- Requirements, use cases, architecture and operations updated before code.

- Added the five independent requests, fixed workflow selection, explicit command dispatch and adapter regressions. Legacy retained report paths remain readable.

## Report

Verified candidate `574eb0c5bd509f3a76e23410a150d33bac6c6a5a`: [51162511587](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51162511587), 316 pytest and 4 Behave scenarios passed. PR #66 squash-merged to DEV `dc2347970fd0d7b67657fa71bcc91a17df10465e`. Combined command activation follows CR-053 integration.
