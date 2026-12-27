---
kind: change_request
component: dispatcher
purpose: Remove the extra command function interfaces and pass typed job modes directly.
id: CR-111
title: Direct command object calls
status: done
requirements: [commands-02, commands-05, commands-06, commands-07, commands-09]
---

# CR 111 — Direct command object calls

## Plan

- Remove the internal handle, execute_request and dispatch_job wrappers. The CLI, handler and executor call the existing objects directly. JobDispatch is a frozen data class with the checked job mode and selection; preserve independent validation of selection and MAIN mode.
- Remove temporary option dictionaries and keep the original workflow inputs, origin forwarding, authorization and command result unchanged. No change to public CLI, GitHub workflow or command syntax.
- Review test_remote.py, the job Behave steps and command design. Move direct test calls and mocks to the corresponding object boundary; preserve actual dispatch arguments and result assertions. No new public contract.
- Verify lint, pytest, Behave, context and exact candidate evidence.

## Report

- [Final run 52076466970](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/52076466970) passed 652 tests, Ruff, context and build/output checks. [PR #140](https://github.com/brainboxemb/exp.2026-019.cbpf-build/pull/140) merged DEV `5d31cf5f`. Initial run needed formatting. Handler tests retain exact repository and recorder checks. Three internal command wrappers removed.
