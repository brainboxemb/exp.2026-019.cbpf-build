---
name: write-architecture
description: Create or change the architecture (docs/architecture.md, docs/architecture/<topic>.md) or a module design (docs/design/<module>.md), or check code against them. Use when asked to design or change the architecture or a module's internals, when a code change touches several modules or the public API, or before assuming a documented part exists. Do not use for requirements (use write-requirements).
---

# Write architecture

Choose the owning product using CLAUDE.md: CI uses ci/docs/ and ci/ci_tools/; the consumer uses docs/ and src/. Use documentation-spec.md sections 2, 3, 6 and 9.

## Understand the design

1. Read the relevant use cases, requirements, existing architecture and actual code/callers. Use the corresponding topic document, not the complete history.
2. Identify entry points, responsibilities, dependencies, data flow, state and external effects. For a change, identify callers, public contracts, error paths and regression risks.
3. Prefer a standard component where it fits. Separate parsing/presentation from application operations, decisions from I/O, and independent responsibilities into cohesive packages. Use composition and explicit dependencies; do not introduce a class, layer or abstraction without a responsibility.
4. Check the intended design against actual imports and calls, including lazy imports, exports and runtime configuration. An architecture drawing alone is not proof. For a documented mismatch, follow section 6 of the specification; fix within the authorized contract, or report a genuinely unresolved choice without inventing behavior.

## Write the documents

- Architecture overview: purpose and main use cases, entry points, package responsibilities, public API, permitted dependency directions, invariants and links to topics. Show the main flow with a diagram when helpful.
- Cross-module topic: explain the operation, component interaction, input/output and failure paths. Add sequence, class or data-flow diagrams when they clarify the design.
- Module design: describe responsibilities, classes/functions, ownership of state, algorithms, external interfaces and relevant errors. Explain why a non-obvious decision was made and which alternative was rejected.
- State the intended design in ordinary engineering English. Name actual files, classes and methods. Keep migration history in the CR. Mark only real unfinished or deviating parts using the specification. Avoid describing nonexistent implementation as delivered.

## Verify

- Check source and package names, actual dependencies and public caller behavior. Check expected failures and side effects, not only happy paths.
- Link existing requirements to relevant modules and tests only where supported by the code. Do not invent requirements or coverage to complete a table.
- Review the affected architecture and tests in the same change; run the applicable verification and context generation. Split documents when useful for navigation, not merely to satisfy a line count.
