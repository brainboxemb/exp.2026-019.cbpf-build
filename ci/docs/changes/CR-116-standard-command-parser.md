---
kind: change_request
component: request
purpose: Use the standard Python argument parser for remote CI commands.
id: CR-116
title: Standard remote command parser
status: in-progress
requirements: [commands-03, commands-04, commands-05, commands-06, commands-07, commands-08]
---

# CR 116 — Standard remote command parser

## Plan

- Replace the five custom from_tokens methods and action match with one argparse grammar using subparsers, positional arguments, types and choices. Argument data classes remain plain typed values. The parser is reused, and invalid input raises ValueError without exiting.
- Preserve all accepted command forms, exact ID/SHA/branch/tag checks, the existing workflow selection rules, final quoted reason and command.json fields. The optional SHA preceding workflow selection and short/explicit merge forms need domain-specific mapping. No change to authorization, operation execution, dependencies or MAIN.
- Review and execute the existing remote tests and job Behave scenarios. Preserve their expectations. Extend the malformed-command table only for argparse-specific option handling (--help, -- delimiter and --reason=), which must not accidentally broaden the remote interface. Check full source tests, Ruff, context and exact candidate evidence.
- The separate local CLI entrypoint and workflow selection syntax are not rewritten in this change.

## Report

- Verification pending.
