---
name: write-document
description: Create or change a requirement or design document. Use for engineering contracts and design decisions. Do not use for change requests, architecture status or Python docstrings.
metadata:
  author: brainboxemb
  version: "0.2.0"
  source: brainboxemb/exp.2026-020.python-project
  adapted_from: brainboxemb/exp.2026-020.python-project
---

# Write document

Provisional: not yet evaluated on real agent runs.

- Search the topic or ID in docs/ first. Extend the owning document; new page only for a separately readable subject.
- Requirements: docs/requirements.md; architecture: docs/architecture.md; operation: docs/operations.md; verification: docs/verification.md; storage: docs/storage.md. Use existing Markdown headings and stable REQ_/DES_ IDs, not a parallel requirements hierarchy.
- Requirement: observable behavior, boundaries and errors. Design: problem, ownership, chosen approach and rejected alternatives. Do not duplicate source API descriptions.
- A scoped page uses the existing YAML frontmatter kind, component, purpose; source links use actual repo-relative paths. Add the page to ci/mkdocs.yml navigation. The context generator derives YAML; do not maintain a manual catalog.
- Code and tests refer to the owning contract using the established requirement role and record_case where appropriate. Search the ID and check the actual links. Update verification scenarios when behavior changes.
- Use CLAUDE.md commands and strict MkDocs verification. Do not claim a rendered document proves behavior.
- CRs use software-change and architecture changes use write-architecture.
