---
kind: change_request
component: cli
purpose: Keep local command definitions independent of implementation module paths.
id: CR-120
title: Direct argparse and public application interface
status: done
requirements: [cli-01, context-06]
---

# CR 120 — Direct argparse and public application interface

## Plan

- Remove the local command() helper, implementation-module string arguments, dynamic imports and header parsing from CLI help. Define commands directly with argparse.add_parser() and set_defaults(). Each handler uses the existing public application methods. Export the existing JobDefinition enum through the application package rather than introducing a second definition.
- Keep all command names, arguments, defaults, operation calls, output paths and exit codes. Help describes user-facing operations; source module headers remain the sole module descriptions for navigation, not CLI help. No production operation or system requirement changes.
- Review test_documentation.py and test_application.py. Replace the nine tests coupling command help to implementation module headers with representative context and hosted-publication help checks. Extend the existing Python-only listener test to run help with YAML unavailable. Keep all operation and argument assertions.
- Verify lint, pytest, Behave, context and exact candidate evidence. No new dependency.

## Report

- [Final candidate run 52097631744](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52097631744) passed 654 tests, Ruff, context and stored output checks. [PR #150](https://github.com/brainboxemb/exp.2026-019.cbpf-build/pull/150) merged DEV `c0749e67`. Seven implementation-coupled help cases removed. First run needed one formatting correction. Commands and MAIN unchanged.
