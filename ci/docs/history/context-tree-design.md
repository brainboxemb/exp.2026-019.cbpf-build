# CR 034 — Local engineering context tree

Implement the first slice of [issue 34](https://github.com/brainboxemb/exp.2026-019.cbpf-build/issues/34). An agent with a working tree runs a named context operation, then reads the relevant directory catalog and individual source/document records. The generator reads Git-tracked and nonignored untracked Python and Markdown files, including uncommitted changes. It never imports project modules, builds wheels, runs tests or renders HTML.

## Intended interface

All generated context records use YAML (`.yml`), consistent with the existing metadata and catalog conventions. The CLI measurement summary remains JSON.

`python -m ci context` writes ignored `build/context/` in the current repository. `--root PATH` selects another Git working tree. This first operation does not change the existing six-task build graph. Use the existing configuration dependency PyYAML and standard Python/Git; no additional package.

- `manifest.yml`: base revision, clean/dirty state, schema and entry points.
- `catalog.yml`: root entries; `tree/<directory>/catalog.yml`: direct children/files, paged for wide directories.
- `tree/<source-path>.yml`: source hash, purpose, public declarations, existing metadata links, explicit references and reverse links. Source paths remain relative to the source repository.
- `contracts/<ID>.yml`: locations of declared requirement/design IDs and explicit source/test/design references where present. These are navigation relations, not observed test coverage.

Use AST and the already established YAML headers, MyST need IDs, record_case calls and MkDocs source-reference directives. Recognize ordinary relative Markdown links. Same-stem test filenames are only convention-based candidates; never assert verified coverage. Do not copy entire source files into the index. Missing or unsupported relationships remain unknown. Authored documents stay authoritative.

## Acceptance

Test a real temporary Git working tree with nested source and documentation, explicit forward/backward relationships, requirement and test references, and a convention-only test candidate. Verify uncommitted edits, nonignored new files, ignored files, deletion, deterministic regeneration, failure on invalid source without replacing valid output, and paged wide directories. Run the existing full CI and generate a context tree for this repository. Record actual measured generation cost. The next slice connects context output to retained documentation artifacts and independent doc/main and doc/dev publication; no generated-branch changes in this slice.
