# Verification specification

## Objective

Demonstrate the behavior of each responsibility, not just a high test count. Tests are grouped by behavior in `ci/tests/`. Native pytest parameterization covers alternatives and invalid inputs; Behave specifies observable use cases against the same planner/executor. Temporary Git repositories exercise real Git semantics without touching source branches.

## Run the checks

From the repository root with Python 3.12:

```bash
python -m pip install -r ci/requirements-dev.txt
python -m pytest -c ci/pyproject.toml ci/tests
python -m pytest -c ci/pyproject.toml ci/tests/planning
python -m behave ci/features
python -m pytest tests
python -m ci build docs --prepare
```

Use the ordinary full CI run for actual wheel creation, tests, strict site generation and retained evidence. Unit tests isolate external calls with mocks; real-process and real-Git tests use local temporary directories. The two packages' tests remain independently executable.

## Test specification

Each row names the test module relative to `ci/tests/`, the purpose, the stimulus and the expected outcome. These are specifications, not measured pass counts.

| Test module | Scenario / input | Required observable outcome |
| --- | --- | --- |
| `planning/test_planner.py` | Explicit scopes, known or unknown changes, merge routes | Correct task set/order; unsupported merge route rejected |
| `planning/test_changes.py` | Real shallow merge candidate, invalid parents or Git failure | Exact changed paths or conservative full fallback |
| `planning/test_targets.py` | [REQ_TARGET_CONFIGURATION](requirements.md#req_target_configuration), [REQ_TARGET_SELECTION](requirements.md#req_target_selection), [REQ_TARGET_RESOLUTION](requirements.md#req_target_resolution) | Unknown/duplicate/unsafe fields refused; correct tasks and event evidence; full fallback |
| `execution/test_cli.py` | Empty, failed setup, normal and docs-only plans | No preparation when empty; blocked tasks after setup failure; correct tool group and call count |
| `execution/test_executor.py` | Native process failure, independent tasks, failing prerequisites | Exit/log preservation; overlap where allowed; dependency blocking without losing independent results |
| `execution/test_benchmark.py` | Paired one/two-worker samples, failed sample | Alternating order and valid medians; incomplete comparison invalidated |
| `reporting/test_manifest.py` | Completed output, symlink, legacy evidence | Inventory hashes and canonical paths; unsafe file rejected; legacy read preserved |
| `reporting/test_partition.py` | Mixed products/reports/logs, early failure | Every retained file in exactly one group; canonical paths; unsafe symlink refused |
| `reporting/test_summary.py` | JUnit leaf suites, malformed/absent evidence, command outcomes | Correct counts, no double count, unknown distinct from zero, escaped readable reports |
| `reporting/test_hosted_timing.py` | Completed attempts and reversed/missing intervals | Native job/step intervals, invalid chronology refused |
| `repository/test_cleanup.py` | Protected/generated/open/merged branches; pagination, advanced ref and run expiry | Only exact eligible topic heads or expired verified run refs may be deleted; preview read-only; lease rejects changed head |
| `repository/test_merge.py` | Route, failed checks, dry run and mismatched head | Correct merge method; no mutation on refusal or preview |
| `repository/test_remote.py` | Owner and unauthorized requests, build/merge/cleanup/release commands | Fixed grammar; unauthorized input never executes; exact revision dispatch; partial failure recorded |
| `repository/test_stage.py` | Complete, partial, corrupt, stale or existing output | Copy verified wheels without processes; reject invalid evidence or overwrite |
| `repository/test_release.py` | Native run/tag identity, old and split artifacts, version mismatch | Exact retained source; report/products only for new path; no draft for wrong version |
| `publication/test_artifact_download.py` | Exact artifact ID, missing/expired/ambiguous artifact, malicious ZIP | Selected download only; traversal and symlinks rejected |
| `publication/test_publication.py` | Report/docs/full profile, corrupt/missing file, wrong destination or PR | Only requested verified data copied; failure leaves no destination |
| `publication/test_publication_source.py` | Native run/PR/branch identity, source changes during transfer | Stale or wrong producer refused; only required groups downloaded |
| `publication/test_run_record.py` | Failed attempt, absent report, compact metadata and invalid counts | Preserve native conclusion and null evidence; no duplicate download or raw private metadata |
| `publication/test_snapshot.py` | Real Git ref update, stale writer, failed mutation, source branch | Parentless snapshot preserves unrelated paths; lease and failure protect ref; source refs refused |
| `publication/test_snapshot_content.py` | Independent MAIN/DEV/TEST, old attempt, damaged product, independent native run attempts | Target-only replacement; hashes checked; stale overwrite refused; one record per ref, unrelated refs untouched |
| `publication/test_hosted_publication.py` | Completed run, disabled/enabled Pages, failed build, final validation | Per-attempt run/build/Pages/doc refs updated selectively on local Git remote; context-only downloads report/context only; stale files removed; corrupted context rejected; no push after final check fails |
| `documentation/test_context.py` | Real Git checkout, explicit source/document/contract relations, dirty edits, deletion, ignored files, wide directories and invalid input | Scoped catalogs and bidirectional references; candidates distinguished from evidence; deterministic regeneration; old output preserved on invalid source; actual CLI generation measured; no authored Markdown copies; source paths preserved; independent context target creates no software or HTML output |
| `documentation/test_documentation.py` | Python source, skill entry points and documentation inventory | Public interfaces documented; every test module described; reference modules exist; canonical Claude skills and agent pointers agree; package status rows present |

The root library uses `tests/test_library.py` to verify its example API independently. See source for the assertions and concrete parameters. Test filenames remain independent so pytest can run a single responsibility or test node.

The named-target tests attach their authored case ID, requirement ID and test intent to native JUnit using `record_case` in `ci/tests/conftest.py`. Parameterized invocations retain separate outcomes. The generated context links declarations, not executed results; read the actual JUnit artifact for pass/fail.

## Executable use cases

`ci/features/build.feature` uses readable scenarios to verify independent CI and library builds, infrastructure/source/documentation changes, dependency failure, empty plans and named PR preview profiles. The steps drive the real planner/executor with a process stub. These are behavioral tests, not hosted GitHub or CAD engine tests.

## Documentation

MkDocs Material renders the current pages and mkdocstrings reads public Python interfaces directly from source. The build is strict. Review architecture diagrams and workflow explanations for correctness; a successful HTML build alone does not establish semantic accuracy.

The documentation tests verify presence of public API docstrings and the test inventory, not prose quality. New behavior must update the corresponding test and specification. Do not add a narrative history entry in place of a test.

## Performance measurement

Prepare tools once, use the same clean Git revision and runner, alternate full builds with one/two workers, and retain every sample. Calculate medians only if all paired samples pass. This measures warm execution, not cold runner allocation or CAD workloads. Use `python -m ci benchmark --repeat 3` after preparation; ordinary PRs do not benchmark.

## Hosted acceptance and evidence

The actual candidate and permanent integrated run must pass for the exact revision. Record source SHA, run/attempt, observed counts, output and failures in [results](history/results.md). A queued run is not success. Real Git snapshot tests are not proof of actual GitHub Pages deployment.

Current gaps: the tests exercise source checkouts and real wheel construction, not a full installed-wheel integration matrix. The first hosted MAIN generated-branch publication has been verified; live Pages deployment, TEST publication and recovery have not. There is no test coverage percentage or lint/type gate claimed. These are explicit boundaries, not reasons to invent new tooling in this restructuring change.
