---
kind: change_request
component: reporting
purpose: "Generate the index without building software or HTML."
id: CR-041
title: Generate the navigation index without building software or HTML
status: done
---

# CR 041 — Generate the navigation index without building software or HTML

## Plan

### Why

The navigation index copied complete Markdown documents. It also depended on a CI build that generated HTML. Neither is needed to find a source file.

On MAIN, run [51001837739](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51001837739) took 34 seconds in CI. Generating the index itself took about 0.27 seconds.

### What changes

| Before | After |
| --- | --- |
| Markdown copied to the index branch | Index points to the original Markdown at its source commit |
| No separate CI request for the index | `python -m ci build context --prepare` |
| HTML-only request also generates the index | HTML and the index are separate targets |

Use the existing CI workflow and generator. Add the remote command `/ci build dev context` (or `main`). A context-only run retains the report and index; it does not build wheels or HTML or update Pages.

Keep normal full DEV and MAIN verification unchanged. Continue to accept older retained index artifacts.

### Tests

- Check that the generated index contains links and descriptions but no copies of source documents.
- Check that the context target selects no software or HTML tasks.
- Check the remote command and exact source revision.
- Run the existing CI and publisher tests.

## Progress

Implemented and merged through [PR #41](https://github.com/brainboxemb/exp.2026-019.cbpf-build/pull/41).

## Report

- Candidate CI [51003081626](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51003081626) passed.
- DEV CI [51004192219](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51004192219) passed.
- Separate hosted context-only timing and publication after MAIN promotion were still open at the end of this change. Check actual artifacts and ref updates before claiming an end-to-end speed improvement.

[Original request](https://github.com/brainboxemb/exp.2026-019.cbpf-build/blob/7ea54462389ce3306c74851a8bb3c7db8f89f1a9/ci/docs/changes/CR-041-independent-context.md)
