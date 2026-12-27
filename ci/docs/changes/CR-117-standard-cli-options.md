---
kind: change_request
component: cli
purpose: Use standard argument parsing for local command routing and the final remote reason option.
id: CR-117
title: Standard CLI routing and reason option
status: done
requirements: [cli-01, commands-08, commands-07]
---

# CR 117 — Standard CLI routing and reason option

## Plan

- Replace the local CLI if-chain with one argparse command choice and lazy command registry. Forward the original remaining arguments to each existing command parser. The two environment-only commands must show help or reject extraneous arguments without executing anything.
- Declare the remote job's final --reason option in argparse. Use shlex for quoted text only, preserve positional report tokens, keep all current valid command forms and reject unknown options. Keep literal reason text starting with a hyphen.
- Keep workflow selection as domain data with names and KEY=VALUE pairs; standard string splitting and existing validation are sufficient. Do not introduce a second option grammar or alter selection contracts.
- Review test_remote.py, test_documentation.py, job Behave and command callers. Preserve existing expectations. Add targeted reason and no-side-effect CLI help regressions. Verify lint, pytest, Behave, context and exact candidate evidence.

## Report

- [Final run 52090933232](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52090933232) passed 657 tests (646 pytest, 11 Behave), Ruff, context and stored output checks. [PR #147](https://github.com/brainboxemb/exp.2026-019.cbpf-build/pull/147) merged DEV `fd85f37f`. Initial run needed one formatting correction. Active commands not changed by that merge.
