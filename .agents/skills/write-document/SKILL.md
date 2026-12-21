---
name: write-document
description: Create or revise an engineering requirement, architecture decision or change request in EXP-019. Do not use for Python docstrings or SKILL.md.
metadata:
  author: brainboxemb
  version: "0.1.0"
  source: brainboxemb/exp.2026-019.cbpf-build
  adapted_from: brainboxemb/exp.2026-020.python-project
---

# write-document

Provisional: not yet evaluated on independent agent runs.

- Requirements belong in `ci/docs/requirements.md`; design and ownership in `ci/docs/architecture.md`; user actions in `ci/docs/operations.md`; test specifications in `ci/docs/verification.md`; storage contracts in `ci/docs/storage.md`. Extend the owning document.
- Record intended changes in `ci/docs/history/<number>-<name>.md` and add a navigation entry in `ci/mkdocs.yml`. Keep actual run observations in the PR review and results page.
- Use a YAML header for a new scoped engineering page. Example:

```yaml
---
kind: requirements
component: build-selection
purpose: Specify the observable contract for named build policy.
---
```

- Define stable IDs as native Markdown headings. Use an ordinary Markdown link from the design section to each satisfied requirement:

```markdown
## REQ_TARGET_CONFIGURATION

Before selecting tasks, validate the root build.yml.

### DES_TARGET_SELECTION

The design satisfies [REQ_TARGET_CONFIGURATION](requirements.md#req_target_configuration).
```

The requirement heading belongs in requirements.md; the design heading belongs in architecture.md. Use the actual invariant and rationale; do not copy source signatures. These IDs are existing examples, not new requirements.
- Include new pages in the MkDocs nav. Do not maintain a manual catalog; `python -m ci context` generates it. Verify the links and strict site using AGENTS.md.
