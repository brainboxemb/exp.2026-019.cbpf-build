---
kind: change_request
component: ci-tools
purpose: Give the CI tool one application API and one local command-line parser.
id: CR-118
title: Central CI application
status: done
requirements: [cli-01, commands-02, commands-03, commands-04, commands-05, commands-06, commands-07, commands-08, commands-09, hosted-publication-03]
---

# CR 118 — Central CI application

## Plan

- Define CIApplication in application.py. It is the entry point for build execution, source navigation, merge, cleanup, storage, Pages, release and reports. Both local and authenticated remote requests call it. Keep the existing operation classes and their validation; do not make a second implementation of merge or storage.
- Move the ten local argparse command definitions out of the functional modules into cli.py. One standard argparse subparser tree owns local command selection and parameters. Remove the dynamic entry-point registry and the per-module CLI functions. The CLI writes local output and reports; it does not select functional operations independently of the application. Keep help text from the source headers and preserve lazy loading of YAML-dependent code.
- Move remote orchestration from CommandExecutor into CIApplication. The remote interface retains authorization, token parsing, native event evidence and response reporting. Preserve the existing difference between a local merge and a remote MAIN promotion, all exact revision checks and the trusted hosted event checks. No change to workflows, command spelling, report formats or branch policy.
- Review test_job.py, test_merge.py, test_cleanup.py, test_remote.py, test_documentation.py, hosted configuration/publication tests and Behave steps. Update only moved entry-point calls and mock locations. Retain all behavioral assertions. Verify both interfaces use the same application methods and that a Python-only listener does not import YAML. Run the full source verification including context.

## Report

- [Final candidate run 52093836261](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52093836261) and [integrated DEV run 52094087384](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52094087384) passed 659 tests, Ruff, context and stored output checks. [PR #148](https://github.com/brainboxemb/exp.2026-019.cbpf-build/pull/148) merged DEV `dca3c167` with active commands `c51170a6`. First run needed formatting. CR-119 separates the application package and moves remaining local operation handling out of the CLI.
