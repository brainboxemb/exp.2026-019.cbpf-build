# CR 042 — Source documentation and independent run storage

> Historical request. See the [original at the previous source revision](https://github.com/brainboxemb/exp.2026-019.cbpf-build/blob/b1b01228af94dd54cc85f39aa9889a9823122a60/ci/docs/history/042-storage-and-docs.md). The plan to move CI documents to the repository root was reversed in [CR 044](CR-044-documentation-spec.md). Current rules are in [architecture](../architecture.md) and [system requirements](../requirements/system.yml).

## Purpose

Restore the repository's architectural boundaries instead of adding another layer. The December 21 design discussion separated reusable build output from run evidence to avoid growing a shared build branch; the owner now explicitly requires one branch per run and a root docs directory. The current storage specification instead describes a shared run snapshot. This change replaces that storage model, not the existing build engine.

## Target layout

| Location | Ownership |
| --- | --- |
| main, dev | Source, build policy and original project documents under docs/ |
| doc/main, doc/dev | Generated YAML navigation, bound to an exact source SHA; no authored document copies |
| build | Latest verified reusable MAIN/DEV output |
| runs/<run-id>-<attempt> | Exactly one completed native CI attempt's compact record.json |
| gh-pages | Published HTML |
| Actions artifacts | Full per-attempt diagnostic and product evidence, retained 30 days |

Use the plural runs/ namespace to avoid Git ref prefix collision with the existing run branch. The existing run branch is read-only legacy history during transition, not written by new publication. Preserve it until the existing records are no longer needed or have been migrated. Do not copy its contents into every new run.

## Implementation boundary

1. Move existing authored ci/docs/ to root docs/, without duplicating files. Update source references, selection policy, MkDocs config, tests and agent entry points. Historical decisions remain historical.
2. Reserve exact runs/<positive-id>-<positive-attempt> refs using the existing snapshot policy. Use one parentless snapshot containing only the native compact record. No checkout of other run branches, no accumulated inventory in a run ref. Keep per-attempt identity and lease safety. Legacy run ref remains protected from topic cleanup.
3. Extend the existing explicit cleanup operation to expire run refs after 30 days, using their verified native record timestamp or trusted generated commit metadata and exact-ref lease. Do not scan all runs during ordinary publication. No deletion of protected, open-PR or ambiguous refs. Preserve the existing topic branch cleanup.
4. Context and HTML remain independent as in CR 041. Do not write generated context into source branches. No new workflows, services, parser, or additional document hierarchy.

## Verification

- Root docs: one source location; existing Markdown links, source metadata links, strict MkDocs build and affected-path selection updated.
- Run snapshots: independent native attempts, including failed builds and retries; a second run cannot modify the first ref, no shared run ref update; source refs rejected and exact lease enforced.
- Cleanup: generated runs excluded from ordinary topic cleanup; explicit retention expires only eligible old snapshots, not recent, protected or ambiguous ones.
- Hosted evidence: verify exact candidate, then integrated revision and publication; inspect two actual run refs and measure publication durations. No claim of successful publication from CI alone.
