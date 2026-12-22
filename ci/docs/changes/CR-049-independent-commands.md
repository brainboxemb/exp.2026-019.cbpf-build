---
kind: change_request
component: ci
purpose: "Activate command implementation independently of MAIN promotion."
id: CR-049
title: Independent command implementation
status: done
requirements: [sys-18, commands-01, commands-02]
---

# CR 049 — Independent command implementation

## Plan

- Intended behavior: retain a small stable owner-only listener on the default branch. It checks out the fixed commands branch at depth one and executes the command implementation from that checkout. Activate a reviewed command revision separately from full product promotion. The command dispatches read-only jobs; it never runs the target PR with its write token.
- Stays the same: owner authorization, one attempt, exact requested revisions, native merge restrictions, command evidence, publication from MAIN. No automatic DEV job and no additional service or listener.
- Levels touched: use cases, system/module requirements, architecture, workflow source documentation, command handler and cleanup.
- Affected code: .github/workflows/commands.yml, .github/workflows/ci.yml, commands/dispatcher.py, planning/cleanup.py, existing tests. The ci.yml read-only job must accept native dispatches from the authenticated GitHub Actions command handler.
- Tests: command parsing and dispatch, cleanup protection, exact handler revision evidence, one explicit hosted PR job and a DEV job. No automatic full build after a DEV merge. No external fork experiment.
- Verification: bootstrap the MAIN listener only, using the previously verified DEV revision on commands. Run a read-only command preview; execute the migration PR through the new command interface. Activate the reviewed handler revision by an explicit fast-forward of commands. Keep MAIN promotion separate.

## Progress

- Baseline: DEV 5d2b22e5ce70a812d2c15db8aebd62b469cafce7; CR-048 candidate passed [51133741474](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51133741474) with 301 pytest tests and 11 Behave scenarios.
- Created commands at the verified integrated DEV revision and a separate change branch.

- Implemented fixed-ref listener, handler identity, cleanup exclusion and read-only job dispatch acceptance; documented GitHub and Woodpecker workflow YAML headers.

- The independent MAIN listener successfully checked out the active commands revision and dispatched PR 60 in command run 51137204702. CI run 51137253380 found missing required exception notes in the new requirements; corrected the notes without changing test expectations.

## Report

- PR 60 candidate d2480882eeace60609335ccd1e6a3a6dbfcc5e9f: [51137606530](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51137606530), 303 pytest tests and 11 Behave scenarios passed.
- Merged to DEV 5b8af8381ed37a84d8fc651c221c6b5c7bfa2808; no automatic DEV job.
- Activated commands at the tested candidate SHA independently of MAIN; [51138047062](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51138047062) records that exact handler and dispatches DEV.
- Explicit DEV job [51138089513](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51138089513): 303 pytest tests and 11 Behave scenarios passed.
- Deviation: verified the listener with an actual read-only PR job rather than a separate preview. No full MAIN promotion.
