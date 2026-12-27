---
kind: specification
component: shared
purpose: "Rules for writing and linking requirements, architecture, code, tests and change requests."
---

# Documentation specification

This file defines how the project is documented. Skills point to its numbered sections. It is a reference, not required reading for every task.

## 1. Principles
- Use plain English. Say what happens, why it is needed and what the reader must do. Name the actual module, file or command; avoid abstract terms when a concrete one is available.
- Each fact lives in one place. Everything else links to it or is derived from it.
- A relation is declared in one direction only. The reverse is derived (section 8).
- The module name is the key. The path tells you where a thing is. Apply the paths relative to the owning product: root for the example library and ci/ for the CI tool. CLAUDE.md binds the actual module and test paths. IDs are local to the owning product.
- Architecture states the required design and boundaries. Do not put migration narratives, historical implementations, progress, or completed CR references in architecture documents. Keep those in change requests. Use a short exception label only for a remaining implementation gap.
- Status labels mark exceptions only. No label means built and conforming.
- What is on the main branch is agreed. Drafts live in a change request or pull request. A replaced document is deleted; git keeps the history.

## 2. Levels

Use cases in `docs/use-cases/uc<nn>-<name>.yml` describe the results a user or another system wants from the software. They precede system requirements; they are not a list of development tasks. Each file has one functional group with a title and optional description. Each case has an actor, a goal expressed by its title, short steps describing the actor-system interaction and optional alternatives. Combine variants of the same goal. Put behavior and rules in linked system requirements, not a second rules list. Aim for no more than about ten cases per group. Link group files from the product's documentation index. The `write-use-cases` skill defines the YAML format. The API in `docs/api.yml` lists command or Python interfaces, signatures, inputs and results as applicable. Keep behavior in requirements and source contracts; put usage examples in operations.

| Level | Answers | File | Derived from |
| --- | --- | --- | --- |
| 0. Use cases | What does the actor want to accomplish? | `docs/use-cases/uc<nn>-<name>.yml` | the need |
| 1. System requirements | What does the system do, seen from outside? | `docs/requirements/sys<group>-<name>.yml` | level 0 |
| 2. Architecture | Which modules, how do they interact, which rules bind them? | `docs/architecture.md`, `docs/architecture/<topic>.md` | level 1 |
| 3. Module requirements | What must this module do? | `docs/design/<module>.yml` | levels 1 and 2 |
| 4. Module design | How is this module built inside? Only when needed. | `docs/design/<module>.md` | level 3 |
| 5. Code and tests | Implementation and verification | `src/<pkg>/<module>.py`, `tests/unit/test_<module>.py`, `tests/integration/test_<topic>.py` | levels 1-4 |

Black-box integration tests verify observable system behavior. Unit tests verify package/module behavior. EXP-019 uses `ci/tests/unit/<package>/` for isolated package tests and `ci/tests/integration/<topic>/` for public command flows and interacting components. Shared test fixtures live under `ci/tests/`. Pytest and Gherkin integration scenarios use the same mock CI environment; the separately selected Gherkin scenarios remain in `ci/features/` and do not repeat pytest command scenarios.

## 3. Paths and names
- Use-case files: `docs/use-cases/uc<group>-<name>.yml`, e.g. `uc02-export.yml`. The numeric prefix defines ordering and stays fixed when the descriptive name changes.
- System requirement files: `docs/requirements/sys<group>-<name>.yml`, one functional group with `group`, `description` and `requirements`. Link the groups from the product index. Keep only system requirements in `docs/requirements/`; put module requirements and design together in `docs/design/`. Existing legacy input remains readable for older projects; do not retain a parallel master list.
- The module name is the file stem in `src/<pkg>/`. Use the same component name for `docs/design/<module>.yml` (module requirements), `docs/design/<module>.md` (design, when needed) and its tests.
- A subject that crosses modules (error handling, data flow, configuration) goes in `docs/architecture/<topic>.md`, linked from `docs/architecture.md`.
- Change requests: `docs/changes/CR-<nr>-<short-name>.md`. A CR records one change. It is not a level.
- Every Markdown document in `docs/` starts with YAML front matter, followed by its Markdown title. Use the Markdown or change-request profile from the header API. Keep the header short; do not repeat requirement text, test lists or implementation status.

Example:

```yaml
---
kind: architecture
component: ci
purpose: Which modules do the work and how they fit together.
---
```

- Every authored Python file starts with a module docstring containing only the YAML header defined by the Python profile of the header API. Use the YAML `purpose` as the navigation summary. Add a human-readable overview below the header when needed to explain use and responsibilities; do not simply repeat the purpose. Add `context` links to the relevant architecture and existing requirements, using repository-relative paths. Only link documents that exist; do not invent requirements or coverage. CLI help describes user-facing commands and arguments independently of implementation metadata.
- The [documentation header API](../ci/ci_tools/documentation/header-api.yml) defines field names, types, required fields and applicable profiles. The parser and tests consume this contract directly. Do not invent extra header fields. Python module purposes explain responsibilities and boundaries when needed; use function/class docstrings for their contracts, and architecture documents for cross-module decisions. A structurally valid header or one-line docstring is not evidence of adequate documentation. Review the content for actual responsibilities, inputs, outputs, failure behavior and non-obvious decisions where relevant.
- File names: lowercase, hyphens, no spaces.

Write requirements so a developer can tell what must happen and when. Use short sentences, name actual inputs and results, and state limits with numbers and units. List separate conditions when they are easier to read than a long sentence. Use technical terms only when they identify a real interface or rule. For example, say that a branch may be deleted only if its commit SHA has not changed since inspection, rather than describing an exact SHA lease.

Write requirements in plain English, with one independently verifiable obligation per ID. State the relevant conditions, observable result and measurable limits. Define unfamiliar product terms in the documentation index. Keep implementation details in design, except user-facing interfaces that are themselves requirements.

## 4. IDs
- Use cases: `uc<group>-<nn>`, e.g. `uc02-03`. The group prefix matches the filename; locate the group with `ls docs/use-cases/uc02-*`. IDs are unique within the owning product. Explicit renumbering requires updating every current reference.
- System requirements: `sys<group>-<nn>`, for example `sys06-02` in `sys06-storage-publication.yml`. The ID prefix matches the group filename. Module requirements: `<module>-<nn>`. IDs are unique within the owning product. Moving a requirement to a different group requires updating its references.
- Number system requirements within their group and module requirements within their file; use the next unused number. For a new group use the next unused group number in the product; for a case use the next unused number within its group. Never reuse either number. No repository-wide counter.
- Never reuse an ID. A removed requirement leaves a gap.

## 5. Links

Declare a relationship once, at its source. Its inverse is generated.

| Relation | From | To | Inverse |
| --- | --- | --- | --- |
| derives_from | Requirement | Use case or parent requirement | derived_requirements |
| implements | Software | Requirement | implemented_by |
| verifies | Test | Requirement or use case | verified_by |
| tests | Test | Software file | tested_by |
| depends_on | Software | Software file | used_by |

- Requirements declare derives_from using the existing `parent` field. System parents may be a use-case ID or list; module parents may name one system requirement ID or a list of the relevant system requirement IDs, or `architecture` with a section note.
- Software may declare `implements` as a YAML ID list or use `Implements <id>.` in a docstring. Tests may declare `verifies` as a YAML ID list or prefix an individual test's first docstring line with one or more comma-separated IDs (for example `sys06-16, hosted-publication-07: ...`). An English Gherkin scenario may declare `@verifies.<id>` tags immediately before its heading. These are explicit links, not a claim that one test covers every condition of the requirement.
- A unit test can declare `tests: [ci/ci_tools/storage/run_record.py]` in its module metadata without a requirement. File links may include `::symbol`. A software module can declare `depends_on` using the same path format. Do not invent requirements or dependencies.
- Keep existing general `subject` metadata for navigation only; it is not proof of verification. Candidate tests inferred from filenames are not declared tests.
- The index validates typed targets within their owning product and derives reverse links. Detailed test outcomes come from the actual test results, not the relationships.

## 6. Status labels
Only for what is not done. No label means built and conforming.

| Label | Meaning |
| --- | --- |
| `not-built` | Does not exist yet. Do not assume it does. |
| `partial` | Exists in part. Say what in the note. |
| `deviates` | Exists but differs from the document. Say how in the note. |

- In YAML: field `status:`, with optional `cr:` and `note:`.
- In Markdown: after the item, `[not-built]`, `[partial CR-021]` or `[deviates: reason]`.
- The change that finishes an item removes its label in the same pull request.
- When code differs from a document, determine the intended contract from the requirement and authorized request. Fix a clear defect within that scope; correct an inaccurate document if the intended contract is unchanged. Record the mismatch and decision in the PR or CR. Ask only when the intended behavior is genuinely unresolved and a choice would change the contract.

## 7. Order of work
- New project: top-down. Use cases, system requirements, architecture, module requirements, code and tests.
- Change: start at the level where the behavior changes. Update the documents of every level it touches in the same pull request. Documents change before the code.
- A CR is needed for a behavior change, a public API change or an architecture change. Not for a small correction without contract change.

## 8. Derived overviews and checks
The generated context is an eight-file navigation index. _manifest.yml identifies the exact checkout; _catalog.yml lists project names from pyproject.toml and the six section files: use-cases.yml, requirements.yml (system requirements only), module_requirements.yml, architecture.yml, modules.yml and tests.yml. Each section groups entries by project. It links original documents and software paths, stable requirement IDs, symbols and explicitly declared tests. It does not copy requirement definitions, full signatures, full docstrings, hashes, raw relationship records or change history. The tests index lists authored test functions and English Gherkin scenarios with their source names, lines, short authored intent and explicit requirement links. A missing purpose or link is not inferred. File-level verifies remains a summary of declared links; it does not apply to every test in that file.

The existing context generator loads use-case and requirement YAML files and rejects: invalid YAML, duplicate id, unknown field, unknown status, unknown parent.

Use the existing `python -m ci context` or `git grep -n "<id>" -- ci src tests docs`. The context generator validates definitions and derives links per owning project. Each use-case group links its source and lists case IDs, titles, derived requirements and declared tests. Each requirement entry identifies the original source and relevant parent, child, implementation and test links. Test records link only declared requirements or software targets. Reverse requirement links identify the test name when declared in an individual test. A static parametrized flag identifies an authored decorator or scenario outline, not the number of collected cases. Concrete parameterized invocations, including fixture expansion and dynamic collection, are recorded in the native JUnit reports under the corresponding build workflow output. The source index does not claim that a test was executed or passed. No separate parser or manual reverse mapping. Missing links do not prove lack of indirect coverage.

## 9. Split and merge
- `docs/architecture.md` over about 100 lines: move a topic to `docs/architecture/<topic>.md`. Keep in `architecture.md` everything that binds other parts: module list, dependency rules, public API, invariants and links.
- A module gets its own requirements file only when its system requirements are too coarse. In a small project levels 1 and 2 may be enough.
- A module design exists only when the internals need explanation.

## 10. Not kept, on purpose
- No status file.
- No separate manually maintained inventory of the current state. Explain the current responsibilities and usage in source and architecture.
- No hand-written table of which module covers which requirement.
- No status field in documents. Only a CR has a workflow status.
