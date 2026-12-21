# Repository-local CI

## Run from the repository root

Python 3.12:

```bash
python -m ci prepare --output RUN_DIR
python -m ci --scope ci
python -m ci --scope library
python -m ci --scope all
python -m ci --scope docs --prepare
```

The CI package has no runtime dependencies. The implementation lives in the standard flat Python package `ci/ci_tools/`, grouped into functional subpackages. The two small files `ci/__init__.py` and `ci/__main__.py` retain the repository-root `python -m ci` command without installing the tooling first. The installed wheel exposes `ci-tools`. The consuming library is at the repository root. Both produce actual wheels; tests run against source in this first experiment. Documentation is generated with MkDocs Material and mkdocstrings, using the existing source docstrings.

`--scope changed --changed src/example.py` exercises explicit selection. The hosted workflow uses `--scope auto --prepare`: a PR targeting DEV selects work from the actual candidate merge tree relative to its verified first parent. A MAIN promotion, push to DEV/MAIN, or unavailable/mismatched comparison runs all checks. Manual scopes remain explicit. Selection reason, compared revisions and changed paths are retained with the run. See [selection](docs/selection.md).

## Architecture

```text
BuildRequest → planner → BuildPlan → executor → TaskRunner
                                      │          ├── subprocess (real)
                                      │          └── stub/mock (tests)
                                      ▼
                                RunRecorder
```

Under `ci/ci_tools/`, `planning/` selects tasks, `execution/` runs dependencies, `adapters/` owns external process calls, and `reporting/` owns evidence. Native Python tools build wheels and run tests. There is no custom test runner.

Unit tests exercise planner, merge route, mock failure and real process adapter. Behave drives the same planner/executor with a process stub. Test failure does not suppress independent checks; dependent checks are blocked. The same executor supports one worker (sequential reference) or two workers (hosted default). Only dependency-ready tasks overlap. For example, CI unit tests and Behave run together after the CI wheel build; both must finish successfully before the library build. Use `--workers 1` or `--workers 2` for comparison. Each task has its own log; console output includes task names.

## Evidence

Each CLI run has its own output directory under `build/`. UTC events, elapsed monotonic durations, command output, exit codes, blocked tasks, source revision, JUnit XML and wheels are retained. With `--prepare`, setup runs only for a nonempty plan. Setup time/logs are retained inside the invocation directory; a failed setup blocks every selected task and returns a failed build. GitHub Actions uploads the evidence even when a task fails (30 days). The completed GitHub job and step intervals are available separately, including checkout, Python setup and artifact upload. With authenticated gh CLI, save the exact completed attempt locally using:

```bash
python -m ci timing 50674416205 --repo brainboxemb/exp.2026-019.cbpf-build
```

This reads native API timestamps and writes hosted-<run>-<attempt>.json. No additional CI job or service is required. Attempt-to-first-job is a scheduling-delay proxy, not a separately measured runner queue. Native metadata has second-level resolution; internal task timing retains subsecond precision.

The workflow contains comments and delegates preparation, route validation and builds to the same Python entry point. See [merge policy](docs/merge-policy.md) for the explicit merge command. No performance claim until real measurements are available.

## Repository maintenance

Use `python -m ci cleanup --repo OWNER/REPO` to preview merged topic branches. Add `--apply` only when deletion is intended. See [branch cleanup](docs/branch-cleanup.md).

## Reuse a completed build

Use `python -m ci stage --source RUN_DIR --revision COMMIT_SHA --output NEW_DIR` to stage the two verified wheels without invoking a build tool. See [artifact reuse](docs/artifact-reuse.md).

## Controlled performance comparison

After preparing the environment, run `python -m ci benchmark --repeat 3`. The command alternates one and two workers on the same prepared checkout, retains each full run, and calculates execution medians only for a complete successful comparison. The optional GitHub manual benchmark input performs the same comparison on one runner. Ordinary PR and push builds do not benchmark. See [performance comparison](docs/benchmark.md).

## Documentation generation

`python -m ci --scope docs --prepare` generates a strict HTML site in the invocation's `documentation/` directory. Only documentation dependencies are installed. A full build also generates the site; source changes regenerate the API reference. The site is retained with the usual logs and timings, not automatically published. See [documentation build](docs/documentation.md).

## Development and release

See [development and agent workflow](docs/agent-workflow.md) for normal PRs, verification, merge and cleanup through GitHub or the terminal. See [release procedure](docs/release.md) for the verified MAIN artifact and draft-release contract.

Prepare a release with `python -m ci release --repo OWNER/REPO --run RUN_ID --attempt 1 --revision MAIN_SHA --tag vVERSION --output NEW_DIR`. Use `--draft --notes FILE` only after creating the verified version tag. The default makes no remote changes.

## Remote commands

Use the owner-only [remote command interface](docs/remote-commands.md) through a GitHub comment or Actions manual form. It runs the existing Python functions on MAIN, and dispatches read-only CI separately for builds.

## Reports

Each hosted build or command renders a native GitHub Actions Job Summary and retains the identical `reports/summary.md` alongside its JSON, logs and other evidence. Re-render existing local evidence without running any task: `python -m ci report --kind build --output build`. See [reporting](docs/reporting.md).

## Proposed next change

Review [target and publication architecture](docs/target-publication-design.md) before implementing YAML targets, the standardized build output directory and Pages publication. The existing commands and workflows remain unchanged.

## Named targets (first implementation)

`ci/build.yml` defines repository targets and event defaults. Install the small configuration dependency with `python -m pip install -r ci/requirements-config.txt`; run `python -m ci build library --prepare` or `python -m ci build docs --prepare`. Automatic PR and push builds select `auto`. Existing `--scope` commands remain available. Publication policies are recorded intent only in this increment; no Pages or remote publication is performed. See [target architecture](docs/target-publication-design.md).

## Canonical output (increment B)

Hosted and local builds now use a unique `build/runs/<id>-<attempt>` directory (random ID locally), with products, documentation, tests, reports, logs and timing subdirectories. The final report writes `reports/summary.md` and `manifest.json`; use `python -m ci report --kind build --output RUN_DIR` to render retained results. Legacy nested artifacts remain readable by release preparation during migration. Commands retain evidence under `build/commands/`. Pages publication is not active yet.
