# CR 038 — Apply the EXP-020 documentation method to EXP-019

EXP-020 is the conceptual Python reference. EXP-019 is the consuming implementation. Apply its source-owned documentation, stable contract identifiers, explicit test links and task skills, starting with named build targets.

Keep the existing MkDocs renderer, architecture, verification and context generator. Express requirements as native Markdown headings with stable IDs. Add module YAML headers and explicit test intent and requirement links. Read the actual JUnit result for a test; a context link is not a pass. Reuse the EXP-020 record_case fixture for the selected tests and index these references using the existing context generator. Extend the existing architecture rather than writing another design manual.

Port the five skills with exact local paths, commands and templates. Keep AGENTS.md as shared root entry and CLAUDE.md as its import. Do not copy manual catalogs from the reference: EXP-019 generates them. Preserve behavior and existing test expectations. Verify the selected links, normal CI and strict documentation build. This is the first functional slice, not a claim that the entire codebase is documented.
