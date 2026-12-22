# CR 034 — Generate and publish a navigation index

## Requested change

Create a local navigation index from Python and Markdown without importing or building the software. Publish the index for DEV and MAIN so an agent can read it without checking out source. Bind it to the exact source revision.

## Historical record

The original request was implemented in two steps. The initial publication design copied Markdown; that decision was replaced by [CR 041](CR-041-independent-context.md). The current contract is in [architecture](../architecture.md).

- [Original local generation request](https://github.com/brainboxemb/exp.2026-019.cbpf-build/blob/b1b01228af94dd54cc85f39aa9889a9823122a60/ci/docs/history/context-tree-design.md)
- [Original publication request](https://github.com/brainboxemb/exp.2026-019.cbpf-build/blob/b1b01228af94dd54cc85f39aa9889a9823122a60/ci/docs/history/context-publication-design.md)
