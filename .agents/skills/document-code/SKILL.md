---
name: document-code
description: Add or revise Python module metadata, API docstrings and source comments in EXP-019. Do not use for engineering Markdown or behavioral test intent.
metadata:
  author: brainboxemb
  version: "0.1.0"
  source: brainboxemb/exp.2026-019.cbpf-build
  adapted_from: brainboxemb/exp.2026-020.python-project
---

# document-code

Provisional: not yet evaluated on independent agent runs.

- Start the module docstring with its responsibility and a YAML header. Example:

```python
"""Validate named build policy and select tasks.

---
kind: implementation
component: build-selection
purpose: Validate permanent build policy and select named task sets.
subject: ci.ci_tools.planning.targets
context:
  requirements: ci/docs/requirements.md
  design: ci/docs/architecture.md#des_target_selection
  verification: ci/docs/verification.md#test-specification
---
"""
```

Use actual repository-relative links. Do not invent a requirement ID or a catalog field for a generated record.
- Public functions/classes use Google-style docstrings for arguments, results and raised errors when applicable. Describe boundary behavior and the contract, not the implementation. For an existing requirement add the exact ID:

```python
def load(text: str) -> Configuration:
    """Validate the complete small schema before any task execution.

    Contract: :need:`REQ_TARGET_CONFIGURATION`.
    """
```

The context generator indexes the requirement role. MkDocs renders the source docstring; the requirements and architecture pages have native Markdown links. Comments explain non-obvious reasons.
- Register a new implementation module in its owning `ci/docs/reference/*.md` page with a single mkdocstrings directive. Do not duplicate its API text.
- Run `python -m pytest -c ci/pyproject.toml ci/tests/documentation -q` and the strict documentation build in AGENTS.md. Check the generated context points to the source, design and tests.
