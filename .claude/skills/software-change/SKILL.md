---
name: software-change
description: Implement a requested behavior change, bug fix or refactoring in this Python project and verify the result. Use when the user asks to change, fix, add or refactor executable code. Do not use for adding a test on its own (use write-test) or for documentation-only changes (use write-requirements or write-architecture).
---

# Software change

Commands and branch policy are in `CLAUDE.md` (linked by `AGENTS.md`). Use `operate-ci` for hosted verification. Documentation structure, IDs and status labels are in `docs/documentation-spec.md`. The canonical header API linked there defines the change-request header; use the provided template. Never invent commands.

## 1. Decide if a change request (CR) is needed
- Behavior, public API or architecture changes: write a CR (spec section 7).
- Small correction with no contract change (typo, one-line fix): no CR. Explain it in the commit message.

## 2. Orient
1. Find the level where the behavior changes: system requirement, module requirement or code only (spec section 2). Open the owning product's system requirements in `docs/requirements/` or module requirements in `docs/design/`.
2. Use the original source and relevant tests. If the context index is available for this revision, use it to locate them (spec section 8).
3. Find users of the symbol in the owning source and test paths from `CLAUDE.md`. Include re-exports in `__init__.py`, fixtures in `conftest.py` and indirect callers. If a call is dynamic and you cannot tell, run the full suite.
4. If the change touches several modules or the public API, follow skill `write-architecture` before planning.

## 3. Plan (CR only)
1. Copy `assets/change-request.md` to the owning product's `docs/changes/CR-<next>-<short-name>.md` (`ci/docs/changes/` for the CI tool). Use the next unused number in that directory.
2. Fill in the Plan. List tests under: review, execute, may change (each with a reason).
3. Check the relevant baseline where a defect needs reproducing. Reuse matching existing evidence instead of repeating an unrelated full build.
4. If `AGENTS.md` says plans need approval, stop here and ask the user.
5. Do not edit the Plan afterwards. Record deviations in Progress.

## 4. Implement
1. Change the documents before the code: requirements first (skill `write-requirements`), then architecture or design (skill `write-architecture`).
2. Make the smallest code change that meets the plan. Keep the public API unchanged unless the plan says otherwise.
3. Never change a test expectation if its contract did not change. If a test fails unexpectedly, find the cause in the code first.
4. Add a test only for new behavior, a boundary or a regression risk (skill `write-test`).
5. Add one line to Progress at each milestone or surprise (red test, deviation, decision). Not after every edit.

## 5. Verify
1. Run the affected tests first using the actual commands in `CLAUDE.md` or `operate-ci`. Run standard full source verification for cross-module changes. Do not select HTML or packaging for ordinary source verification.
2. If a test fails, fix the cause. Do not skip, delete or loosen the test.
3. A queued, skipped or unrelated run is not evidence.

## 6. Deliver
1. Record the verified candidate SHA, commands, run links, results, changed tests, deviations and open risks in its PR. Do not change a verified candidate solely to copy run results into the CR before merging.
2. Correct any implementation-status labels as part of the change itself. Follow the branch policy in `AGENTS.md`; merge only the verified candidate.
3. Copy the verified evidence into the CR Report and set `status: done` with the next independently planned change. If no further change is planned, close the report in a documentation-only PR with context verification; do not rerun unrelated software jobs just to record evidence.
4. To resume, read the Plan, the last Progress entries and the linked PR verification evidence. A dispatched or queued job is not verified evidence.
