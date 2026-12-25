---
kind: change_request
component: reporting
purpose: Identify who or what triggered every hosted build and retain any optional requester-supplied reason.
id: CR-078
title: Build request provenance
status: planned
requirements: [sys04-06, sys05-15, sys05-16, sys05-17, sys05-18, sys05-19, sys05-20]
---

# CR 078 — Build request provenance

## Plan

- Intended behavior: start every PR, DEV and MAIN build report with the original request, distinguishing the requester and requesting application from the technical executor. Identify the actual event for automatic MAIN verification (promotion candidate, MAIN update or verification dispatched after promotion); preserve the original trigger on a retry and distinguish any retry initiator. Show unavailable values explicitly. Accept an optional reason on explicit PR, DEV and MAIN requests, preserving it with the original trigger across dispatch, execution, retention and retries. Do not invent a reason or use it to identify the trigger. Retain the same request information in the build evidence and display it in the Actions Summary.
- Stays the same: owner authorization, selected workflows, source SHA guards, explicit PR and DEV triggering, standard MAIN selection, automatic MAIN verification, output retention and existing result reporting. Existing commands without a reason remain valid. Proposed syntax: append `--reason "Verify CR-077 after merging PR #101"` to an explicit job command; define parsing, bounds and escaping in the design. Reason text is data, never shell code or an authorization input. Derive the trigger from event metadata, not a user-entered explanation. Do not require a reason for automatic builds.
- Levels touched: system requirements, architecture, module requirements, code and tests. The requirements are specified first; the implementation design and detailed test selection still need review before code changes.
- Affected code to review: `ci/ci_tools/commands/request.py`, `ci/ci_tools/commands/dispatcher.py`, `.github/workflows/commands.yml`, `.github/workflows/ci.yml`, `ci/ci_tools/execution/job.py`, and the reporting and storage packages. Determine exact interfaces and callers before implementation.
- Tests:
  - Review: command parsing, dispatch, execution, report rendering, retained evidence and controller summary tests.
  - Execute: explicit PR, DEV and MAIN requests with and without a reason; quoted reason containing spaces and punctuation; invalid or repeated reason options; unchanged existing commands; direct manual workflow dispatch; automatic MAIN candidate and update events; verification dispatched after promotion; delegated request versus bot execution; retry; missing source metadata; failure report and missing report; safe handling of original command, reason text and event metadata. Preserve existing authorization and selection regressions.
  - May change: report layout assertions and request fixtures only where the new contract requires it.
- Verification: targeted source tests followed by `python -m pytest -c ci/pyproject.toml ci/tests`, `python -m behave ci/features`, Ruff and `python -m ci context`. Verify real hosted provenance after separate trusted command activation when authorized. No MAIN promotion as part of the requirements change.

## Progress

- 2026-12-25: The [original issue comment](https://github.com/brainboxemb/exp.2026-019.cbpf-build/issues/63#issuecomment-8073373880) records `brainboxemb` and the ChatGPT Codex Connector application, and the original command. It is the source request for the reported DEV example, run [51828823943](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51828823943).
- 2026-12-25: The owner narrowed the draft scope to the actual trigger and its origin. Removed the proposed reason argument before implementation; all new requirements concern reporting. Implementation and verification remain open.


- 2026-12-25: The owner reinstated the optional reason. Restored the draft sys04-06 obligation and added sys05-20 for its display; trigger identity remains independent of the reason. No executable changes yet.

- 2026-12-25: Design: a standalone trigger collector at the trusted controller SHA produces attempt metadata before source validation; source job retains it under its manifest. The dispatcher forwards a single JSON input. MAIN keeps its own workflow and supports a compatibility dispatch until that workflow is promoted. Detailed module contracts and operating example added.

- 2026-12-25: Implemented the optional reason parser, authorized-origin forwarding, controller trigger preparation and source report/record retention. Added targeted tests for parser, dispatch, automatic events, retries, missing evidence, report escaping and retained metadata. Verification remains pending.

- 2026-12-25: [51832361925](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51832361925), source `c6241e10`: 523 pytest cases passed, one failed because the navigation fixture enumerates the exact system requirements; all four Behave scenarios passed. Ruff lint passed, but three files needed formatting. Updated only the changed traceability expectations, applied the reported formatting and made the controller's unavailable-trigger notice explicit.

## Report

- Candidate implementation and tests committed; hosted verification and controller activation not yet completed.
