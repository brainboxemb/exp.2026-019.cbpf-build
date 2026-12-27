---
kind: change_request
component: ci-tools
purpose: Separate application models and dispatch from interface parsing and presentation.
id: CR-119
title: Application package and thin CLI
status: done
requirements: [cli-01, commands-03, commands-04, commands-06, commands-09, hosted-01, hosted-publication-03, cleanup-04, merge-01]
---

# CR 119 — Application package and thin CLI

## Plan

- Replace application.py with an application package. Keep CIApplication in application/application.py, put Request and argument models in model.py and workflow dispatch in dispatch.py. The interface imports the application; the application no longer imports the interface.
- Move local merge and cleanup recording, timing file writes and default build output selection into CIApplication. The existing remote operation methods still call the same merge and cleanup operations. Move hosted publication output and summary writing into the reporting package; CIApplication invokes it. Keep terminal output, syntax errors and exit-code conversion in cli.py.
- Preserve exact command syntax, paths, report fields, event log contents, hosted trust checks and mutation rules. No workflow changes or new dependencies.
- Review test_application.py, test_remote.py, test_merge.py, test_cleanup.py, test_job.py, hosted configuration/publication, timing and documentation tests and the job Behave steps. Update moved imports and mocks, retaining existing assertions. Extend the shared-application test to check retained local cleanup evidence; call the application directly to verify failed cleanup evidence and hosted runner outputs without CLI. Verify full source tests, Ruff, context and candidate output evidence.

## Report

- [Final candidate run 52095953922](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52095953922) and [integrated DEV run 52096154018](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52096154018) passed 661 tests, Ruff, context and stored output checks. [PR #149](https://github.com/brainboxemb/exp.2026-019.cbpf-build/pull/149) merged DEV `0dad9cbc`, active commands `6601e57d`. Initial run needed one unused import removal and two formatting corrections.
