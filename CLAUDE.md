# Claude Code — EXP-019

EXP-019 is the repository-local Python CI tool. This repository owns its documentation rules and skills.

## Finish the requested work

- Work through the entire authorized task in the current session. A commit, PR, dispatched job or merge request is an intermediate result, not a reason to stop.
- Continue through the relevant checks, fix failures, confirm the authorized merge and verify any requested publication against the actual target SHA. Follow `operate-ci` for job selection and evidence.
- While CI runs, continue independent work within the requested scope when possible. Do not start redundant builds, repeatedly request approval already given, or ask the user to say "continue" at each step.
- Stop only when the requested result is verified, a real blocker prevents further progress, or the execution environment cannot continue. Report the exact outstanding step and evidence in the latter cases. Never claim completion from a queued job or promise background work. Do not expand authorization to MAIN promotion or unrelated changes.

## Task skills
- [Operate CI](.claude/skills/operate-ci/SKILL.md) — select, run and inspect existing CI jobs and merge verified changes.
- [Software change](.claude/skills/software-change/SKILL.md) — behavior changes, defects and refactoring.
- [Write use cases](.claude/skills/write-use-cases/SKILL.md) — numbered functional groups, actor, short steps and alternative outcomes.
- [Write requirements](.claude/skills/write-requirements/SKILL.md) — system and module requirements in YAML.
- [Write test](.claude/skills/write-test/SKILL.md) — behavioral tests.
- [Write code documentation](.claude/skills/write-code-documentation/SKILL.md) — explanatory file headers, classes, functions and test scenarios.
- [Write architecture](.claude/skills/write-architecture/SKILL.md) — architecture and inline exception labels.
- [Skill authoring](.claude/skills/skill-authoring/SKILL.md) — write or revise a skill.

## Project facts
- Tooling: `ci/ci_tools/` (functional packages); tests: `ci/tests/unit/<package>/` and `ci/tests/integration/<topic>/`; library: `src/` and `tests/`. Unit tests exercise a package in isolation; integration tests exercise the real public interface and interacting packages with external services simulated. Behave integration scenarios stay in `ci/features/` and use the same `ci/tests/support/mock_ci.py` environment as pytest; do not duplicate scenarios across frameworks.
- Shared rules: [docs/documentation-spec.md](docs/documentation-spec.md). Choose owning product first: CI tool docs are `ci/docs/`, code `ci/ci_tools/`, tests `ci/tests/`; root `docs/`, `src/`, `tests/` belong to the consumer. CI [requirements](ci/docs/requirements/), [architecture](ci/docs/architecture.md), [API](ci/docs/api.yml), [use-case groups](ci/docs/index.md), [operations and test commands](ci/docs/operations.md), [publication](ci/docs/architecture/publication.md). Module keys use hyphens instead of underscores.
- Navigation without checkout: read `_manifest.yml` and `_catalog.yml` on `doc/dev`, `doc/main` or `doc/pr-N`. Check the exact source SHA. Open the relevant flat section index (use-cases.yml, requirements.yml (system), module_requirements.yml, architecture.yml, modules.yml or tests.yml), then the original source at the recorded revision. If absent or stale, read targeted source and docs directly. Locally run `python -m ci context`; open `build/context/_catalog.yml`.
- Architecture and requirements describe the intended design, not migration history, progress or earlier implementations. Put change rationale and verification results in the CR. Mark only actual implementation gaps using the specification's exception labels.
- Change requests: next unused number in the owning product's docs/changes/ using the software-change template; never reuse existing numbers. For CI, use ci/docs/changes/. No separate approval for explicitly authorized work. Requirement IDs are product-local; look up the project name and ID in requirements.yml for system requirements or module_requirements.yml for module requirements.
- Standard repository jobs in `.ci/` (`pr.yml`, `dev.yml`, `main.yml`); explicit custom jobs in root `job.pr.yml` / `job.dev.yml` select native `.woodpecker/` workflows; PR and DEV also accept explicit workflow names and test selectors in the owner command; `python -m ci job` invokes Woodpecker. See [Explicit jobs](ci/docs/architecture/job.md).
- Use-case and system requirement IDs include their group number (e.g. uc01-02, sys06-02); system requirements link to use cases via parent. For this project this supersedes the older system-parent restriction in the generic write-requirements skill. Integration tests may name a use-case ID as described in the specification.

## Develop and test the CI tool

Follow the [Python coding standard](ci/docs/coding-standard.md). Ruff configuration is in `ci/pyproject.toml`.

Python 3.12 and Git. Run from the repository root.

```sh
python -m pip install -r ci/requirements-dev.txt
python -m ruff check --config ci/pyproject.toml ci
python -m ruff format --check --config ci/pyproject.toml ci
python -m ci --help
python -m pytest -c ci/pyproject.toml ci/tests/unit/repository/merge/test_merge_routes.py::test_merge_routes -q
python -m pytest -c ci/pyproject.toml ci/tests/integration/commands/test_commands.py -q
python -m pytest -c ci/pyproject.toml ci/tests/unit
python -m pytest -c ci/pyproject.toml ci/tests/integration
python -m pytest -c ci/pyproject.toml ci/tests/integration/publication/test_hosted_publication.py::test_generated_context_survives_invalid_replacement -q
python -m behave ci/features --name 'Execute only the requested workflow and retain its result'
python -m pytest -c ci/pyproject.toml ci/tests
python -m behave ci/features
```

- Use `ci.ci_tools` for direct Python imports from this checkout.
- The first pytest example selects one unit test; the second runs the basic public commands in the isolated mock CI environment. The next two select an entire layer, and the hosted publication example selects one integration case using real local Git. The first Behave command selects one scenario.
- The commands above run from source. They do not require a CI wheel or a consumer wheel.
- When invoking pytest from the repository root, always supply `ci/tests` or a narrower CI test path together with `-c ci/pyproject.toml`. The config argument alone does not select only CI tests.
- Select the relevant tests first. Run the entire CI suite for cross-module changes.
- Other jobs and repository commands: [API](ci/docs/api.yml) and [operations](ci/docs/operations.md). For hosted operation (including connector-only work), follow `operate-ci`. No local execution claim. No repo_map.py or configured static type checker. Find test intent and API details in source; search with git grep or the existing context generator.

## Repository policy
- Topic PR to DEV: squash; DEV to MAIN: merge commit. For DEV, explicitly select candidate work and merge separately; integrated DEV verification is explicit. MAIN verification runs .ci/main.yml. Use the expected-head guard. Never force-push source branches.
- The owner-authorized same-repository CI job builds and stores local results on one runner with contents write permission. Do not execute fork PRs. Privileged commands and explicit publication use the fixed, explicitly activated trusted commands branch. Activate reviewed commands independently, not automatically on DEV merge. See ci/docs/architecture/commands.md. Never evaluate user text as shell.
- Preserve behavior, native job evidence and existing regressions. Never change expectations just to get green. Organize functional packages; keep decisions separate from I/O within each responsibility.
- Follow the operating manual for cleanup, release provenance and remote commands. Do not silently rebuild or reuse a tag. Do not report queued or unrelated runs as success.
- Every authored Python file has a YAML-only module docstring, per documentation-spec.md section 3. Use the YAML purpose as navigation metadata. The [header API](ci/ci_tools/documentation/header-api.yml) defines its format. Add a useful human-readable overview below the header as described in the coding standard; do not add tests solely to enforce prose. Keep links to existing documents only.
- Write comments and docstrings in plain engineering English, naming actual files, arguments, commands and failure cases. Follow the comments and docstrings section of the coding standard and write-code-documentation. Use Google-style public docstrings and type hints. Declare direct unit-test software links with tests in test module metadata. Use Implements <id>. or implements for module contracts, and requirement ID on the first test docstring line or verifies for requirement tests. No new dependency without approval.
- Measure before optimizing. No extra service or new tooling without a demonstrated need.
