---
kind: change_request
component: ci-lint
purpose: "Adopt reproducible Python lint and format checks."
id: CR-066
title: Python quality checks
status: in-progress
requirements: []
---

# CR 066 — Python quality checks

## Plan

- Define a concise Python coding standard referencing PEP 8, PEP 257 and Google-style docstrings. Pin Ruff as a development tool and configure Python 3.12, width 100, E/F/I/UP/B/SIM (except E501).
- Provide a separate native ci-lint workflow that checks lint and formatting without modifying source.
- Measure the existing violations before fixing them. Review safe fixes and manual corrections, preserve behavior and metadata. No blanket suppressions or unsafe fixes.
- After the baseline is clean, enable ci-lint in standard PR, DEV and MAIN jobs; keep custom selection unchanged. Verify full tests, documentation and lint. No static type-checker or new runtime dependency.

## Progress

- Baseline DEV 4ef32bec7f632817d12b3e67e3c5fa366e3520e1: [51435324941](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51435324941) passed 387 tests and scenarios. No configured linter or formatter before this change.

- First lint-only run [51437907727](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51437907727) installed Ruff 0.17.8 and found 62 lint violations (38 import-order, 4 unused imports, 3 UTC upgrades, 17 other findings). Formatter reported 55 of 110 Python files would change. This is the expected failing baseline.

- Applied the safe Ruff patch to 57 Python files; resolved the remaining nested test context findings manually. [Candidate verification 51543375423](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51543375423) at `90686f46` passed 383 pytest tests and four Behave scenarios, but reported one lint finding and one formatting difference. Corrected both in `afaa525f`; no test expectations or Ruff rules were weakened.

- Lint-only [51546313294](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51546313294) at `afaa525f`: all checks passed, 110 files already formatted. Enabled ci-lint in .ci/pr.yml, .ci/dev.yml and .ci/main.yml. Custom jobs remain unchanged. The existing Woodpecker CLI runs workflows sequentially; no scheduler change is part of this CR.

## Report

Pending verification.
