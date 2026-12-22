---
name: write-requirements
description: Add, change or remove system or module requirements in docs/requirements/*.yml. Do not use for architecture or module design.
metadata:
  author: brainboxemb
  version: "0.3.0"
  source: brainboxemb/exp.2026-020.python-project
  adapted_from: af2b4eeaafe7498704d696663a3059dffdf6c84c
---

# Write requirements

Provisional: not yet evaluated on real agent runs.

Levels, paths, IDs, links and labels: docs/documentation-spec.md §§2–6. Resolve docs/requirements/ relative to the owning product using CLAUDE.md.
- System behavior: system.yml. Module-specific behavior: <module>.yml only if system requirements are too coarse. Search the topic before adding an entry.

```yaml
component: planning-targets
requirements:
  - id: planning-targets-02
    text: A named target selects only its requested tasks.
    parent: sys-01
```

System files omit component and parent. Required id/text; module parent required. Optional status, cr, note only (spec §6). One testable obligation per sentence; no implementation details.
- New ID: next unused number in that file; never reuse deleted IDs. Mark unfinished items. Change tests only for changed behavior; on removal update source Implements and test first-line links.
- Check YAML with PyYAML, unique IDs, parent exists or architecture with note. Search ID in src/tests/docs; run existing requirement validation in CLAUDE.md. No handwritten reverse links.
