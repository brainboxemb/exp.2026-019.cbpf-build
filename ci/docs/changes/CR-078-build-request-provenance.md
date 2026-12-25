---
kind: change_request
component: reporting
purpose: Make the origin and reason for every hosted build visible.
id: CR-078
title: Build request provenance
status: planned
requirements: [sys04-06, sys05-15, sys05-16, sys05-17, sys05-18, sys05-19]
---

# CR 078 — Build request provenance

## Plan

- Intended behavior: allow an explicit reason with PR, DEV and MAIN job requests. Start the build report with the original request, distinguishing the requester and requesting application from the technical executor. For automatic MAIN verification, identify the actual event (candidate or MAIN update); preserve the original request on a retry. Show unavailable values explicitly. Retain the same request information in the build evidence and display it in the Actions Summary.
- Stays the same: owner authorization, selected workflows, source SHA guards, explicit PR and DEV triggering, standard MAIN selection, automatic MAIN verification, output retention and existing result reporting. Reason text is data, never shell code or an authorization input. A reason is optional for explicit requests; absence must be visible.
- Levels touched: system requirements, architecture, module requirements, code and tests. The requirements are specified first; the implementation design and detailed test selection still need review before code changes.
- Affected code to review: `ci/ci_tools/commands/request.py`, `ci/ci_tools/commands/dispatcher.py`, `.github/workflows/commands.yml`, `.github/workflows/ci.yml`, `ci/ci_tools/execution/job.py`, and the reporting and storage packages. Determine exact interfaces and callers before implementation.
- Tests:
  - Review: command parsing, dispatch, execution, report rendering, retained evidence and controller summary tests.
  - Execute: explicit PR, DEV and MAIN requests with a supplied reason; missing reason; automatic MAIN candidate and update events; delegated request versus bot execution; retry; missing source metadata; failure report and missing report; safe handling of reason text. Preserve existing authorization and selection regressions.
  - May change: report layout assertions and request fixtures only where the new contract requires it.
- Verification: targeted source tests followed by `python -m pytest -c ci/pyproject.toml ci/tests`, `python -m behave ci/features`, Ruff and `python -m ci context`. Verify real hosted provenance after separate trusted command activation when authorized. No MAIN promotion as part of the requirements change.

## Progress

- 2026-12-25: The [original issue comment](https://github.com/brainboxemb/exp.2026-019.cbpf-build/issues/63#issuecomment-8073373880) records `brainboxemb` and the ChatGPT Codex Connector application, but its command contains no explicit reason. It is the source request for the reported DEV example, run [51828823943](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51828823943).
- 2026-12-25: Specified the required behavior in the command and reporting system requirements. Implementation and verification remain open.

## Report

- Requirements only; no executable code changed and no behavioral tests run.
