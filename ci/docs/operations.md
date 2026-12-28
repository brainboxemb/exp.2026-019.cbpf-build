---
kind: operations
component: ci
purpose: "Commands for building, testing, merging, cleanup, release and recovery."
---

# Operations

Run the commands below from the repository root with Python 3.12 and Git. For why the tool works this way, see [architecture](architecture.md). For user goals, see [use-case groups](index.md). The [API](api.yml) lists the available interfaces.

## Run the CI tool from source

No CI wheel is required to invoke the tool. Install its configuration dependency and select a command:

```sh
python -m pip install -r ci/requirements-config.txt
python -m ci --help
```

For developing and testing the CI tool itself, use the commands in root `CLAUDE.md`. For a recorded source-only test run, run `python -m ci job` (standard PR job).

## Execute a job

Install Woodpecker CLI v3.21.0 from its official release and put it on PATH. With Python, Git and Bash available, run:

```sh
python -m pip install -r ci/requirements-config.txt
python -m ci job
```

Edit job.pr.yml or job.dev.yml for explicit custom work. Standard files are .ci/pr.yml, .ci/dev.yml and .ci/main.yml. Each file independently selects native workflows and parameters. Workflows prepare their own tools. The execution module retains the exact request, exit code, logs and native test evidence under build/runs/. See [Explicit jobs](architecture/job.md). The following owner commands use the independently activated commands branch:

| Command | Operation |
| --- | --- |
| `/ci job pr PR` | Standard PR job at its exact head. |
| `/ci job pr PR custom` | PR custom job at its exact head. |
| `/ci merge PR` | Merge independently; no automatic DEV job. |
| `/ci job dev` | Standard integrated DEV job. |
| `/ci job dev custom` | Explicit custom integrated DEV job. |

To bypass job files, append workflow names and optional selectors after the PR number or branch target. For example:

```text
/ci job dev ci-pytest PYTEST_SELECTION=ci/tests/integration/execution
/ci job pr PR ci-pytest PYTEST_SELECTION=ci/tests/integration/execution/test_job.py::test_changed_checkout
/ci job dev ci-pytest PYTEST_SELECTION=ci/tests/unit/commands/test_request.py::test_optional_reason_does_not_change_selection[dev]
/ci job dev context
```

A pytest node ID may include a parameter case in brackets. Pass the exact node ID as one selector; only that collected case is run. Without a selector the chosen test workflow runs its full directory. Only explicitly named workflows run. Ordinary PR and DEV jobs do not build HTML or packages. Select context for navigation; select docs only for HTML verification or publication. The same selection is available locally:

```sh
python -m ci job --selection 'ci-pytest context PYTEST_SELECTION=ci/tests/integration/execution'
```

The stable MAIN listener loads the active commands branch; no full promotion is needed. Existing publication and release operations remain separate.

## MAIN verification

The fixed .ci/main.yml selects full verification, documentation, context and packaging. MAIN promotion and integrated MAIN checks execute this request. To run it locally:

```sh
python -m ci job --request .ci/main.yml
```

For ordinary PR and DEV jobs, use .ci/pr.yml and .ci/dev.yml. Select a custom file locally with --request job.pr.yml or --request job.dev.yml; hosted custom selection requires the explicit custom token. Packaging runs only when selected; its native workflow checks its own output. GitHub CI retains the original results without making a second staged copy. Use the separate stage or release command when reusing verified packages. The Python API is documented in [API](api.yml).

## Find a requirement, code or test

For the CI tool, start with `ci/docs/requirements/` (system), `ci/docs/design/` (module requirements and design), `ci/ci_tools/` or `ci/tests/`. The example library uses root `docs/`, `src/` and `tests/`.

```sh
git grep -n "job-01" -- ci/docs ci/ci_tools ci/tests
python -m ci context
```

The context command creates eight YAML files in build/context. Start with _manifest.yml and _catalog.yml; then open use-cases.yml, requirements.yml (system), module_requirements.yml, architecture.yml, modules.yml or tests.yml as needed. Entries are grouped by project name from pyproject.toml. The index contains source paths, public symbol names, short authored purposes and declared links, not copied requirement definitions or full test descriptions. It does not import source, run tests or build HTML.

To index another checkout, use `python -m ci context --root PATH`. Keep its build/ directory ignored by Git. The command includes tracked and nonignored untracked Python, current documentation and contract YAML files. Hidden paths and generated build/dist files are excluded. It reports the file count, size and duration.

Without a checkout, read `_manifest.yml` and `_catalog.yml` on doc/dev, doc/main or doc/pr-N. Compare the manifest's source SHA to the branch you intend to change. Follow the relevant catalog entry, then fetch the original source at that SHA. If the index is stale or missing, read the source directly. Regenerate after edits or deletions. A dirty checkout's index is not evidence for a committed revision.

The index shows declared links. A filename match is only a suggested test; a requirement link does not prove that the test passed. Read the actual JUnit result.

## Test a change

Read `tests.yml` on the matching `doc/` branch for individual test functions, scenarios and their declared requirements. Read the native JUnit XML in `output/ci-pytest/tests/ci-unit.xml` or `output/ci-behave/tests/behave/` on the matching `build/` branch for the concrete executed cases and outcomes. The filename `ci-unit.xml` covers both CI pytest layers; use the recorded test file paths and suite breakdown to distinguish them. Each CI pytest case with a declared requirement prefix has a `verifies` property in native JUnit, including failed, skipped and parameterized cases. Unlinked cases have no such property. Use the actual file and test name to find the authored scenario; a property identifies the intended test, not whether it passed. The source selection regression compares every collected CI pytest function and its declared requirement properties with the generated source index. It does not execute the full test suite a second time. Compare the source revisions in the documentation manifest and workflow record; a narrow test selection is not a full-suite result.

To test source code without creating wheels, install `ci/requirements-dev.txt` and run the relevant suite directly:

```sh
python -m pytest -c ci/pyproject.toml ci/tests/unit -q
python -m pytest -c ci/pyproject.toml ci/tests/integration -q
python -m pytest -c ci/pyproject.toml ci/tests/integration/commands -q
python -m pytest -c ci/pyproject.toml ci/tests/integration/execution/test_job.py -q --tb=short
python -m pytest -c ci/pyproject.toml ci/tests
python -m behave ci/features
python -m pytest tests
```

Tests live with their product. The CI tool has two pytest layers:
- `ci/tests/unit/<package>/`: call a package's functions or classes directly, using small input files and substitute external dependencies.
- `ci/tests/integration/<topic>/`: exercise the real CLI, application and interacting packages, or use local Git/processes and the actual workflow configuration. Start with `integration/commands/` for the public command flows. The `mock_ci` fixture uses `ci/tests/support/mock_ci.py`, shared with Behave, to create a temporary checkout and bare Git remote, simulate GitHub CLI responses and native workflow output, and refuse unregistered external calls. Git transport is file-only. MockCI coordinates the checkout and real CLI calls; `mock_github.py` supplies the simulated GitHub CLI and artifacts, `mock_woodpecker.py` supplies native workflow output at the real report paths. Its default pytest report contains one simulated unit case; a scenario may supply different XML through `mock_ci.woodpecker.pytest_report` to test actual parsing and recovery, and `hosted_runs.py` supplies retained run fixtures. Hosted publication tests are grouped by Pages, build storage, context storage, recovery and workflow configuration. Snapshot tests in `integration/storage/` use a shared empty bare Git remote where needed, and separate ref updates, build files and logs, workflow output, context inventories and Pages snapshots.
- `ci/features/`: Gherkin scenarios for direct job execution and refused PR job requests. The pytest command suite covers successful owner dispatch and merge; those scenarios are not repeated in Behave.

Read the test docstrings and assertions for inputs and expected results. The source selection tests collect the unit and integration directories independently and check that their union is the entire CI pytest suite, without consumer or support tests. Use case links describe the tested behavior, not proof of a real hosted deployment or manual command activation. Select either pytest layer in a hosted job using `PYTEST_SELECTION=ci/tests/unit` or `PYTEST_SELECTION=ci/tests/integration`. The standard job still runs all pytest tests and Behave; neither selection builds wheels or HTML. The build report shows each requested workflow's observed result and exit code before the native test counts. A missing marker is unavailable, and a start marker without an exit code means the final result is unavailable. Declared output paths are not proof that the files were produced. The native test report shows the total and separate counts for the suites actually reported. Read the optional test_suites mapping in job.json or record.json for the same breakdown. Missing suite rows do not establish that zero tests ran.

Use the full build before promotion. It builds both wheels, runs the test suites and checks the MkDocs site in strict mode. Local Git tests and mocked GitHub calls do not prove that hosted publication works. Record the exact revision, run IDs and results in the PR review.

## Make a pull request

1. Create a topic branch from the latest DEV. Read CLAUDE.md and the relevant requirements and source. Read architecture if the change crosses module boundaries.
2. Choose a maintainable solution that fixes the cause. Refactor affected components where needed; keep unrelated changes out of scope. Update affected requirements and tests if behavior changes. Follow the software-change skill.
3. Run focused tests and open a PR to DEV. Check the actual candidate run and its results.
4. Squash-merge only after the exact candidate has passed.
5. Request an integrated DEV job only when needed. Cleanup is separate.

To promote, open a DEV-to-MAIN PR. Check the full native MAIN promotion candidate. Use a merge commit, not a squash merge. Then check the permanent MAIN run. Promotion is not a release.

```sh
gh pr create --base main --head dev --title "Promote DEV to MAIN"
python -m ci merge PR_NUMBER --repo OWNER/REPO --dry-run
python -m ci merge PR_NUMBER --repo OWNER/REPO
```

Both the local and remote merge commands use the same merge operation to check the current PR, allowed route, successful retained DEV build evidence or native MAIN candidate check, and exact head SHA. A successful selected job does not imply that the standard PR job or software tests ran; select verification appropriate to the change before requesting a merge. Dry-run makes no changes. The command cannot lock the target branch or replace GitHub branch protection. Never force-push MAIN or DEV.

## Remote commands

An owner can submit a single-line command in a GitHub issue or PR comment, or use Actions → CI commands → Run workflow (MAIN).

| Command | What it does |
| --- | --- |
| `/ci job pr PR` | Standard PR job. |
| `/ci job pr PR custom` | Execute job.pr.yml. |
| `/ci job dev` | Standard DEV job. |
| `/ci job dev custom` | Execute job.dev.yml. |
| `/ci job dev context` | Generate only the navigation index. |
| `/ci job dev docs` | Generate only the HTML site. |
| `/ci job pr PR ci-pytest PYTEST_SELECTION=ci/tests/integration/execution` | Run a selected test directory on the PR. |
| `/ci job main` | Execute the full MAIN verification request. |
| `/ci job dev ci-pytest context --reason "Verify CR-078"` | Run the selected workflows and record an optional reason. |
| `/ci merge PR check` | Check whether the exact PR head can be merged. |
| `/ci merge PR` | Merge with the required method. DEV merge does not dispatch CI. |
| `/ci cleanup preview` | List branches that can be removed. |
| `/ci cleanup apply` | Remove eligible branches using exact Git leases. |
| `/ci cleanup branch NAME HEAD_SHA preview` | Preview removal of one reviewed topic branch. |
| `/ci cleanup branch NAME HEAD_SHA apply` | Remove only that exact reviewed topic branch, even if unmerged. |
| `/ci timing RUN ATTEMPT` | Read completed hosted job and step timings. |
| `/ci publish RUN ATTEMPT` | Explicitly publish Pages from the exact successful retained build. |
| `/ci build store RUN ATTEMPT` | Store the available output of exactly one completed CI attempt on its matching build branch. |
| `/ci release prepare RUN ATTEMPT MAIN_SHA v0.1.0` | Verify and download retained MAIN output. |
| `/ci release draft RUN ATTEMPT MAIN_SHA v0.1.0` | Create a draft release for an existing verified tag. |

The MAIN listener runs the trusted implementation from the fixed commands branch. See [Commands](architecture/commands.md). The workflow and Python both verify the owner's numeric GitHub ID. Only the fixed command grammar is accepted; no arbitrary shell, paths, flags or repository names. Targeted cleanup accepts one validated branch name as data, never as a shell expression. PR and run numbers must be positive integers. Job and merge commands resolve the current SHA. Prefer the short command for normal requests; supply an explicit 40-character SHA only when a specific revision is required. The report retains the original submitted command and records the resolved source revision separately. Merge applies by default; check verifies eligibility without merging. The older explicit-SHA merge syntax with preview or apply is still accepted. External or edited comments, bots and reruns cannot execute commands.

For any PR, DEV or MAIN job, an optional `--reason "text"` may appear once at the end of the command. The existing 512-character single-line limit includes the reason. The reason is literal text, not an instruction to the shell. The build trigger is always determined from the actual event. The report shows the original requesting account and available application, source link, command, optional reason and workflow actor. A retry also shows its initiator.

A successful command reports a request or completed operation, not the result of a separately dispatched build. GitHub may suppress a new push workflow after a token-authenticated merge, so MAIN promotion still dispatches its existing full verification. DEV merge does not dispatch. CI refuses to build if the branch moved. If a separate dispatch fails after merge, request verification of the new SHA; do not merge again.

Submit one command at a time: GitHub concurrency may replace a pending run. The issue/PR reply links to the Actions run, which retains command.json and operation evidence for 30 days.

## Clean up branches

Preview first, then apply when the result is correct:

```sh
python -m ci cleanup --repo OWNER/REPO
python -m ci cleanup --repo OWNER/REPO --apply
```

A topic branch is eligible only when its current head matches a merged same-repository DEV PR and no open PR uses it. Keep MAIN, DEV, commands, the default branch and protected branches. Generated refs have their own rules in [publication](architecture/publication.md). Explicit cleanup removes verified closed PR build and documentation snapshots and retired per-attempt run refs. The retired run and build123 refs may be removed by exact named owner request only.

The command reads all API pages. A Git lease prevents deletion of a changed head; it does not prevent creation of a new PR. Do not create PRs for branches while cleaning them. Configure Git authentication before applying (for example `gh auth setup-git`). Read the decisions and results under build/commands/. Do not run cleanup as part of every build.

For an obsolete branch not eligible under automatic cleanup selection, review its commits and PR status first. Targeted cleanup can discard unmerged work. It selects only the named ref at the requested SHA, rejects permanent, generated, protected and open-PR refs (except explicitly retired legacy run and build123 storage), and uses the same Git lease. Preview before applying:

```sh
python -m ci cleanup --repo OWNER/REPO --branch NAME HEAD_SHA
python -m ci cleanup --repo OWNER/REPO --branch NAME HEAD_SHA --apply
```

The remote equivalents are `/ci cleanup branch NAME HEAD_SHA preview` and `/ci cleanup branch NAME HEAD_SHA apply`. A refusal is a failed command; no other branch is selected.

## Reuse a build

Copy existing verified wheels rather than building them again:

```sh
python -m ci stage --source build/runs/RUN_ID-ATTEMPT --revision COMMIT_SHA --output build/staged
```

The command also accepts an extracted retained artifact. It checks the source SHA, clean initial checkout, full passing result and wheel hashes. It copies one wheel per package and the original report. It refuses to overwrite an existing destination; a failed check leaves no staged directory. Hashes detect damage, not authenticity. Use a trusted producer. Staging never waives the required permanent MAIN build.

## Prepare a release

Use the successful full MAIN push or dispatch run for the exact version commit, not a feature PR artifact.

```sh
python -m ci release --repo OWNER/REPO --run RUN_ID --attempt 1 \
  --revision MAIN_SHA --tag v0.1.0 --output build/release-v0.1.0
```

The command verifies the run, revision, wheel hashes and version tag, and records the source in release.json. It reads the report and product groups (or the older single artifact). Preparation is local; it does not create a tag or release.

For a draft, first create the version tag at the exact verified commit. Never move or reuse a tag. Use a new output directory and add `--draft --notes RELEASE_NOTES.md`. The command creates a draft with the existing wheels and provenance reports. Review the version, commit, assets and notes before publishing it explicitly on GitHub.

The website alternative is to download the named successful MAIN run's report and products, extract them together and run stage as above. Create the draft from those verified files. If evidence is missing, expired, failed or mismatched, stop; do not silently rebuild.

## Reports and timing

After extracting run evidence:

```sh
python -m ci report --kind job --output RUN_DIR
python -m ci report --kind command --output RUN_DIR
```

Use /ci timing RUN ATTEMPT for actual hosted job and step durations. The native job record contains measured invocation and total durations.

## Build output

Read the latest output directly on build/main, build/dev or build/pr-N. Open record.json first to confirm the latest job's exact revision, run, attempt and outcome. Open output/<workflow>/record.json for the latest result of an individual workflow and its own source commit, test selection and output files. Read logs/build/ for up to ten combined build logs; the latest job record links to its log when available. See the [storage layout](architecture/publication.md#storage). No checkout or artifact download is needed for these reads.

Storage runs after execution on the same runner, using the local output even on failure when the source checkout is available. Verified successful context updates doc/dev, doc/main or doc/pr-N directly. For a PR, request `/ci job pr PR context` or combine context with other workflows. The standard job is unchanged. Closed PR documentation refs are removed by the existing `/ci cleanup apply` command. Each build updates the executed workflow directories and retains other workflow output. The build branch still contains one parentless commit. Results from separate attempts are not a combined successful job. Historical attempts remain in Actions artifacts. Recover a missed storage operation with /ci build store RUN ATTEMPT. It updates only affected workflows, refuses an older replacement of a newer workflow, and does not rebuild or publish navigation or the website. Closed PR targets are eligible for explicit cleanup.

## Publication and recovery

For the branch and artifact layout, read [publication](architecture/publication.md). Explicit Pages publication runs on trusted MAIN using retained CI output. A repository administrator enables Settings → Pages → Source: GitHub Actions. The publisher does not change this setting.

Pages is separate from build and context storage. Request /ci publish RUN ATTEMPT with the exact successful retained run and attempt. To redeploy the existing website snapshot without downloading producer artifacts or building again, choose redeploy. Verify storage and Pages deployment separately.
