# CR 041 — Independent engineering navigation

> Historical request. See the [original at the previous source revision](https://github.com/brainboxemb/exp.2026-019.cbpf-build/blob/b1b01228af94dd54cc85f39aa9889a9823122a60/ci/docs/history/independent-context-design.md). Current rules are in [architecture](../architecture.md) and [system requirements](../requirements/system.yml).

## Problem

The generated context is an index, not a document repository. It copies entire Markdown documents unnecessarily and a hosted documentation request currently builds HTML before generating context. MAIN run 51001837739 measured context generation at 0.271 s, while the full CI took 34 s. Publication run 51001942766 also prepared Pages, which is not required for navigation alone.

## Requested change

- Generate only navigation metadata from source; original Markdown and Python remain authoritative at the manifest revision. Keep the root explanatory README, authored docstrings, summaries and contract links.
- Add an explicit named `context` target with no software or HTML tasks. It invokes the existing context generator; no separate generator or workflow. The existing CI workflow accepts a context-only request; remote command `/ci build dev context` or `/ci build main context` uses that same target.
- Keep normal integrated verification and full publication policy unchanged in this change. A context-only run retains the report and context inventory; trusted publication updates run history and the matching doc ref only. HTML-only requests no longer implicitly generate navigation.
- Preserve exact revision, checksum and trusted MAIN checks. Legacy retained context artifacts containing Markdown copies remain readable by the publisher during transition.

## Verification

Extend context tests to assert no Markdown source copies, original source paths and descriptions, deterministic regeneration. Verify context target selects zero software/site tasks and invokes generation using the existing CLI. Check remote grammar and exact revision dispatch. Existing full CI and publisher regressions remain required. After promotion measure a real context-only run from request to doc ref, confirm no package or HTML artifact and no Pages update. Distinguish generator time from runner, transport and Git writes. Target: minimize overhead; do not claim a wall-clock guarantee before measurement.
