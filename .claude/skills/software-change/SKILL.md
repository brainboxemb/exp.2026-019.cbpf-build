---
name: software-change
description: Implement a requested behavior change, bug fix or refactoring in this Python project and verify the result. Use when the user asks to change, fix, add or refactor executable code. Do not use for adding a test on its own (use write-test) or for documentation-only changes (use write-requirements or write-architecture).
---

# Software change

Commands and branch policy are in `AGENTS.md`. Documentation structure, IDs and status labels are in `docs/documentation-spec.md`. The canonical header API linked there defines the change-request header; use the provided template. Never invent commands.

## 1. Decide if a change request (CR) is needed
- Behavior, public API or architecture changes: write a CR (spec section 7).
- Small correction with no contract change (typo, one-line fix): no CR. Explain it in the commit message.

## 2. Orient
1. Find the level where the behavior changes: system requirement, module requirement or code only (spec section 2). Open that requirement in `docs/requirements/`.
2. Run `python tools/repo_map.py --module <name>`. If the script does not exist, open the source file and its test file (spec section 3).
3. Find users of the symbol: `grep -rn "<symbol>" src tests`. Include re-exports in `__init__.py`, fixtures in `conftest.py` and indirect callers. If a call is dynamic and you cannot tell, run the full suite.
4. If the change touches several modules or the public API, follow skill `write-architecture` before planning.

## 3. Plan (CR only)
1. Copy `assets/change-request.md` to `docs/changes/CR-<next>-<short-name>.md`. Next number: highest in `docs/changes/` plus 1.
2. Fill in the Plan. List tests under: review, execute, may change (each with a reason).
3. Run `pytest -q --tb=short`. Write the result and the commit SHA as the first line of Progress.
4. If `AGENTS.md` says plans need approval, stop here and ask the user.
5. Do not edit the Plan afterwards. Record deviations in Progress.

## 4. Implement
1. Change the documents before the code: requirements first (skill `write-requirements`), then architecture or design (skill `write-architecture`).
2. Make the smallest code change that meets the plan. Keep the public API unchanged unless the plan says otherwise.
3. Never change a test expectation if its contract did not change. If a test fails unexpectedly, find the cause in the code first.
4. Add a test only for new behavior, a boundary or a regression risk (skill `write-test`).
5. Add one line to Progress at each milestone or surprise (red test, deviation, decision). Not after every edit.

## 5. Verify
1. Run `pytest tests/unit/test_<module>.py -q`, then the full suite, then lint and types (commands in `AGENTS.md`).
2. If a test fails, fix the cause. Do not skip, delete or loosen the test.
3. A queued, skipped or unrelated run is not evidence.

## 6. Deliver
1. Fill in the Report: commands, revision SHA, results, changed tests, deviations, open risks.
2. Remove or change the status label of every item this change finished (spec section 6).
3. Set `status: done`. Follow the branch policy in `AGENTS.md`.
4. To hand over or resume: read the Plan and the last 5 lines of Progress.
