---
kind: change_request
component: context
purpose: Keep navigation tests independent of the evolving requirement inventory and correct inaccurate architecture descriptions.
id: CR-080
title: Navigation contract and architecture consistency
status: done
requirements: [context-02, sys07-03, sys03-07, sys03-10, sys03-11]
---

# CR 080 — Navigation contract and architecture consistency

## Plan

- Quality plan [#104](https://github.com/brainboxemb/exp.2026-019.cbpf-build/issues/104), Q07, Q09 and Q11. The actual-repository navigation test duplicates the current requirement inventory; adding a valid requirement caused a failure during CR-078. Derive the expected cases and parent links independently from authored YAML, compare the complete indexed result and extend the isolated fixture with an added requirement. Keep existing invalid-input, product separation and preservation tests.
- Correct the job diagram and dispatcher description: the combined build/storage job has contents write permission and no persisted checkout credentials. Show the actual hosted publication coordinator in the architecture overview. Correct cleanup-01 parent links to repository cleanup requirements; retain its existing behavior.
- Keep the deliberately chosen job file locations, public commands, navigation format and production behavior unchanged. No generator rewrite or new dependency.
- Review and execute the context tests, Ruff, full source verification and context generation. May change the duplicated-inventory test because it asserts a changing repository inventory rather than the stable generator contract. All other behavior remains unchanged.

## Report

- [Run 51923379949](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51923379949), source `e32f5a1d`: 545 pytest cases passed, Ruff and context passed, build and output evidence verified. Behave was not selected; production behavior was unchanged. [PR #106](https://github.com/brainboxemb/exp.2026-019.cbpf-build/pull/106) was merged to DEV `0e897ed1`. The final report is recorded here with the next independently planned change rather than triggering a separate rebuild.
