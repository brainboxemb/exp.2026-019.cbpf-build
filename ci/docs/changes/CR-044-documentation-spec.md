---
kind: change_request
component: ci
purpose: "Put CI documentation and requirements in the CI directory."
id: CR-044
title: Put CI requirements in the right place and simplify documentation
status: done
requirements: [sys-01, sys-02, sys-03]
---

# CR 044 — Put CI requirements in the right place and simplify documentation

## Plan

### Why

The CI tool is a separate Python package, but its requirements and design were mixed with the example library's documentation. Some rules also appeared in more than one file. An agent should be able to find the right requirement, the code that implements it and the test that checks it without reading unrelated documents.

### What changes

| Before | After |
| --- | --- |
| CI requirements in root docs/requirements.md | CI requirements in ci/docs/requirements/*.yml |
| CI architecture and verification in root docs/ | CI architecture and verification in ci/docs/ |
| Separate architecture-status.md | Labels next to unfinished items in architecture or requirements |
| Requirement IDs repeated in test metadata | Requirement ID on the first line of the test docstring |
| Old writing skills | Five new skills, maintained in .claude/skills/ |
| Index cannot read requirement YAML | Existing index reads YAML and links it to code and tests |

Keep the shared documentation rules in root docs/documentation-spec.md. Keep the existing source and test directories. The build tool must work as before; no new dependencies or workflows.

### Tests

Review the named-target tests and context tests. Run the existing full CI. Add a check that a root documentation change does not build the CI website, and a check that the same requirement ID can exist independently in the CI tool and example project. Only update test links and path expectations; keep existing behavioral assertions.

## Progress

- Baseline DEV: 73e429edfe3f63f0062c7153a48746f19e6ba313, run 51008826627 passed.
- Owner clarified that the CI tool owns its own documentation. The implemented paths above reflect that decision.
- Original plan and implementation history: [PR #44](https://github.com/brainboxemb/exp.2026-019.cbpf-build/pull/44) and [original CR text](https://github.com/brainboxemb/exp.2026-019.cbpf-build/blob/b1b01228af94dd54cc85f39aa9889a9823122a60/ci/docs/changes/CR-044-documentation-spec.md).

## Report

- Candidate [51014576764](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51014576764): 258 CI unit tests, 11 BDD scenarios, six library tests and strict MkDocs passed.
- Merged to DEV at b1b01228af94dd54cc85f39aa9889a9823122a60; integrated [51014970173](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51014970173) passed.
- Promotion candidate [51015060033](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51015060033) passed. Live MAIN publication and timing are separate checks in PR #45.
- No production build policy change other than the requested separation of consumer and CI documentation paths.
