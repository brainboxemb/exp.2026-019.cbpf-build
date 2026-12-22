# Claude Code — EXP-019

EXP-019 is the repository-local Python build tool. It applies the documentation method developed in EXP-020.

## Task skills
- [Software change](.claude/skills/software-change/SKILL.md) — behavior changes, defects and refactoring.
- [Write use cases](.claude/skills/write-use-cases/SKILL.md) — external actor, input, flow and result.
- [Write requirements](.claude/skills/write-requirements/SKILL.md) — system and module requirements in YAML.
- [Write test](.claude/skills/write-test/SKILL.md) — behavioral tests.
- [Write architecture](.claude/skills/write-architecture/SKILL.md) — architecture and inline exception labels.
- [Skill authoring](.claude/skills/skill-authoring/SKILL.md) — write or revise a skill.

## Project facts
- Tooling: `ci/ci_tools/` (flat setuptools package); tests: `ci/tests/<responsibility>/`; library: `src/` and `tests/`. Tests are grouped by behavior, not necessarily one module per source file.
- Shared rules: [docs/documentation-spec.md](docs/documentation-spec.md). Choose owning product first: CI tool docs are `ci/docs/`, code `ci/ci_tools/`, tests `ci/tests/`; root `docs/`, `src/`, `tests/` belong to the consumer. CI [requirements](ci/docs/requirements/), [architecture](ci/docs/architecture.md), [API](ci/docs/api.yml), [use cases](ci/docs/use-cases.yml), [operations and test commands](ci/docs/operations.md), [publication](ci/docs/architecture/publication.md). Module keys disambiguate duplicate file stems (planning-targets, adapters-targets), using hyphens instead of underscores.
- Navigation without checkout: read `manifest.yml` and `catalog.yml` on `doc/dev` or `doc/main`. Check the exact source SHA. If absent or stale, read targeted source and docs directly. Locally run `python -m ci context`; open `build/context/catalog.yml`.
- Change requests: next unused number in the owning product's docs/changes/ using the software-change template; never reuse existing numbers. For CI, use ci/docs/changes/. No separate approval for explicitly authorized work. Requirement IDs are product-local; use contracts/ci/ for CI in the generated index.
- Root `build.yml` owns permanent build policy; workflows own triggers, runners and permissions. No unreviewed job.yml or second execution path.

## Commands
Python 3.12, Git, from repository root:
```sh
python -m pip install -r ci/requirements-config.txt
python -m ci build ci --prepare
python -m ci build library --prepare
python -m ci build docs --prepare
python -m ci build context --prepare
python -m ci --scope all --prepare --workers 2
python -m pytest -c ci/pyproject.toml ci/tests/planning/test_targets.py -q --tb=short
```
The last command assumes the development tools have been prepared. Connector-only: use native CI, job Build and test for PRs; Build verification for integrated branches. No local execution claim. No repo_map.py or configured lint/type gate. Find test intent and API details in source; search with git grep or the existing context generator.

## Repository policy
- Topic PR to DEV: squash; DEV to MAIN: merge commit. Require green CI for the exact candidate and verify integrated revision. Use the expected-head guard. Never force-push source branches.
- Keep CI read-only. Privileged commands and publication execute trusted MAIN, never candidate code. Never evaluate user text as shell.
- Preserve behavior, selected task evidence and existing regressions. Never change expectations just to get green. Keep independent packages and planning separate from I/O.
- Follow the operating manual for cleanup, release provenance and remote commands. Do not silently rebuild or reuse a tag. Do not report queued or unrelated runs as success.
- Use Google-style public docstrings, Implements <id>. for module contracts, requirement ID on the first test docstring line, and type hints. No new dependency without approval.
- Measure before optimizing. No extra service or new tooling without a demonstrated need.
