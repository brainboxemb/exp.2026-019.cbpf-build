---
id: CR-044
title: Apply supplied YAML documentation specification
status: planned
requirements: [sys-01, sys-02, sys-03]
---

# CR 044 — Apply supplied YAML documentation specification

## Plan
- Adopt EXP-020 CR 016's supplied specification and five canonical Claude skills. Existing requirements become authoritative YAML; architecture marks exceptions inline. Remove the superseded status file.
- Stays the same: build selection, remote authorization, source revision checks, publication safety, branch policy and existing regression expectations. No new workflow, dependency or repo_map tool.
- Levels: documentation method, requirements, architecture, generator, code/test links. Preserve existing two-package and responsibility-based test layout; record its binding in CLAUDE.md. Qualify colliding module keys (planning-targets and adapters-targets), use hyphens for underscores. Do not restructure executable packages merely to match the sample.
- Update the existing context generator to discover requirement YAML and first-line test/Implements links; derive reverse parent relationships. Continue reading earlier source metadata where supported; no second generator.
- Tests: review and execute existing full CI and generator regression fixtures. May change only traceability IDs, document paths and assertion of the newly declared requirements; preserve old supported input and behavioral outcomes. Add a YAML/links regression fixture and verify exact candidate and integrated DEV.

## Progress
- Baseline DEV 73e429edfe3f63f0062c7153a48746f19e6ba313, run 51008826627 successful.

- Owner correction: CI requirements, architecture, verification and change requests belong to ci/docs/. Root docs/ contains shared specification and consumer documentation. Keep module IDs scoped to the owning product; no duplicate files.

## Report
Exact run evidence and unresolved gaps in review.
