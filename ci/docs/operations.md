# Operating the repository

Run these commands from the repository root with Python 3.12 and Git. For design decisions, read [architecture](architecture.md).

## Local build

Install the configuration dependency, then select an existing named target from root `build.yml`:

```bash
python -m pip install -r ci/requirements-config.txt
python -m ci build ci --prepare
python -m ci build library --prepare
python -m ci build docs --prepare
python -m ci build context --prepare
```

The existing `--scope ci|library|docs|all` interface remains available, as does `--scope changed --changed PATH`. Use `--workers 1` for a sequential reference or `--workers 2` for parallel execution. A local invocation does not publish to GitHub. All invocation evidence is under `build/runs/`. Root `job.yml` is not implemented; do not create an unused configuration.

## Local engineering context

After checkout, generate the compact navigation tree without building software, running tests or rendering the site:

```bash
python -m pip install -r ci/requirements-config.txt
python -m ci context
```

Open `build/context/catalog.yml`, then the relevant directory catalog or the direct `tree/<source-path>.yml` record. A CI requirement ID can be read at `contracts/ci/<ID>.yml`; consumer requirements use `contracts/<ID>.yml`. All paths in these records are relative to the generated context root or the source root as indicated by their field. `source` and `target` refer to source paths; `record`, `catalog` and page `path` refer to generated files. Use the actual source for changes; the index is navigation, not a second specification. Regenerate after edits or deletions. The manifest identifies the base commit and dirty state; a dirty tree is not evidence for the committed revision.

To index another Git working tree, invoke the same command from this tool's checkout with `--root PATH`. The output is that tree's `build/context/`. Ensure `build/` is ignored in that repository. The generated context is YAML. The command reports files scanned, output count, bytes and duration as a compact JSON summary, not the whole index. Git-tracked and nonignored untracked Python, Markdown and authored requirement YAML files are included; hidden paths and build/dist directories are excluded. Explicit YAML context links, supported MyST need/record_case relationships, MkDocs source directives and simple relative Markdown links are indexed. The requirement index separates `contracts/ci/` for the CI tool from `contracts/` for the consumer. Same-stem test candidates are not verified coverage. Unsupported syntax or absent relationships must not be treated as proof of no dependency.

For a connector-only agent, read `catalog.yml` from `doc/dev` or `doc/main`. Read the relevant child catalog and source/document record. Follow the record's `source` field to the original Markdown at the manifest revision; no Markdown copies are generated. Fetch Python source using the exact `source_revision` from `manifest.yml`, not the moving branch tip. A snapshot can lag source while CI runs; compare source revision to the intended branch before using it. Integrated pushes and successful explicit context-only requests produce the context artifact. Trusted MAIN publishes it without a producer checkout. To refresh navigation without building wheels or HTML, use `/ci build dev context` or `/ci build main context`, or run CI with target `context`. The `docs` target builds HTML only. No local checkout is required for reading the published snapshot.

## Development workflow

### Purpose

Use GitHub pull requests as the development boundary. The same procedure applies to a human using the GitHub website, a terminal agent with GitHub CLI, or an agent with a GitHub connector. GitHub hosts the branches, PRs and CI results; repository-local Python owns the build, selection, merge policy and cleanup decisions.

### Normal change: topic branch to DEV

| Step | GitHub website | Terminal / agent |
| --- | --- | --- |
| 1. Start | Open DEV and create a topic branch from it | `git switch dev && git pull --ff-only && git switch -c feature/example` |
| 2. Implement | Edit the topic branch | Read CLAUDE.md; modify the relevant files and tests |
| 3. Test | Inspect candidate CI when available | `python -m ci --scope ci --prepare` or the appropriate scope |
| 4. Open PR | Pull requests → New pull request; base DEV, compare topic | `gh pr create --base dev --head feature/example --title "Describe change" --body "Purpose, changes and tests"` |
| 5. Verify | PR Checks → Build and test; inspect run logs and evidence artifact | `gh pr checks PR_NUMBER`; inspect actual run and artifact |
| 6. Merge | Select **Squash and merge** | `python -m ci merge PR_NUMBER --repo OWNER/REPO` |
| 7. Confirm | Actions → successful DEV push build | Confirm the integrated SHA and its successful push run |
| 8. Cleanup | Delete merged topic branch if unchanged and no open PR uses it | `python -m ci cleanup --repo OWNER/REPO`; then `--apply` |

For a connector-based agent, use the native repository operations to read DEV, create the topic branch, commit changes, create the PR, inspect its exact head and check results, and squash-merge with an expected-head guard. Do not claim that a local shell command ran if the connector performed the equivalent operation. If a capability is unavailable, state that rather than bypassing safeguards.

### Promotion: DEV to MAIN

1. Confirm the latest DEV push build passed.
2. Open a PR with base MAIN and compare DEV; do not make a separate promotion topic branch.
3. Check the full candidate build, including artifact staging, and record its run.
4. Choose **Create a merge commit** in GitHub or use the same local merge command. Never squash DEV into MAIN.
5. Check the permanent MAIN push build and record its exact commit. Release is a separate operation; see [release procedure](operations.md#release-preparation).

```bash
gh pr create --base main --head dev --title "Promote DEV to MAIN" --body "Verified DEV revision and evidence"
python -m ci merge PR_NUMBER --repo OWNER/REPO --dry-run
python -m ci merge PR_NUMBER --repo OWNER/REPO
```

### Agent operating contract

Read CLAUDE.md and the relevant requirement and code. Use the existing planner and test tools. A behavior change requires a matching requirement and test. Read architecture when a change crosses module boundaries. Preserve failed run evidence, fix the cause, and repeat only the necessary checks. Do not infer success from a queued run or a successful unrelated commit. Record the PR, head SHA, test counts and permanent branch run before reporting completion. Keep MAIN and DEV; never force-push them. Branch cleanup is a separate operation. A release must have a verified MAIN source and exact build provenance.

The merge command is the preferred terminal route. Website merges and connector merges must follow the same policy; the command is not server-side enforcement. Do not add a separate merge bot.

### Remote agent invocation

An agent without shell access uses [remote commands](operations.md#remote-commands) by placing an owner-authored `/ci ...` comment. Read the resulting Actions run and command evidence. A build or post-merge verification request is asynchronous in GitHub; its command success does not prove that the separately dispatched CI run passed. Verify the exact target revision before reporting success.

## Merge policy

| Source | Target | Method |
| --- | --- | --- |
| Topic branch | DEV | Squash merge |
| DEV (same repository) | MAIN | Merge commit |

Use the same tested Python route policy in CI and the explicit merge command.
From the repository root, with authenticated GitHub CLI:

```bash
python -m ci merge 1 --repo brainboxemb/exp.2026-019.cbpf-build --dry-run
python -m ci merge 1 --repo brainboxemb/exp.2026-019.cbpf-build
```

The command selects the method, checks PR state and the named CI job, binds the API merge to the observed head SHA, and retains a decision/result log. Dry-run performs no write. It never uses admin bypass or deletes branches. Branch deletion is a separate [cleanup command](operations.md#branch-cleanup).

This is a repository-local command, not server-side enforcement: other GitHub clients can bypass it without rulesets. The expected head guard does not lock the target branch. Native GitHub protections, if configured later, remain authoritative. There is no automatic promotion.

For the exact steps in the GitHub website, terminal or agent connector, see [development workflow](operations.md#development-workflow). Promotion is not a release; see [release procedure](operations.md#release-preparation).

## Remote commands

### Purpose

A connector-based agent can create GitHub comments but cannot run Python on a runner or call workflow_dispatch directly. The commands workflow converts an explicit owner request into a call to existing Python functions. Developers can also use Actions → CI commands → Run workflow (MAIN).

```mermaid
flowchart TD
    A[Owner comment or manual input] --> B[Trusted MAIN workflow]
    B --> C[Identity and command validation]
    C --> D[Existing Python adapter]
    D --> E[JSON evidence and result comment]
    D --> F[Read-only CI dispatch if required]
```

| Comment | Operation |
| --- | --- |
| `/ci cleanup preview` | Inspect eligible remote branches, no deletion |
| `/ci cleanup apply` | Apply existing exact-head cleanup policy |
| `/ci merge PR HEAD_SHA preview` | Check route, candidate status and exact head |
| `/ci merge PR HEAD_SHA apply` | Merge with the required method, then request full CI |
| `/ci build dev library` | Request library-only CI on current DEV |
| `/ci build main docs` | Build HTML on current MAIN |
| `/ci build dev context` or `/ci build main context` | Generate and publish navigation only |
| `/ci timing RUN ATTEMPT` | Collect completed hosted timing |
| `/ci release prepare RUN ATTEMPT MAIN_SHA v0.1.0` | Download and verify retained MAIN output |
| `/ci release draft RUN ATTEMPT MAIN_SHA v0.1.0` | Create draft for an existing verified tag, with provenance notes |

The command must be a single line. PR and run numbers are positive integers;
SHAs are full 40-character hashes. No arbitrary shell, flags, paths, branch
names, repository names or user-supplied scripts. The repository is taken
from the actual GitHub event. Draft creation does not publish or create tags.

### Authentication and execution boundary

This personal-repository experiment authorizes only the GitHub repository
owner's numeric user ID. Both the workflow condition and Python check the
native event; external comments, bot identities, edited comments and reruns
cannot execute commands. No organization-wide access or extra secret is
required. Trusted MAIN code executes with a repository-scoped token. Build
requests dispatch the normal read-only CI workflow on DEV/MAIN; they never
execute topic or DEV code in the privileged command job.

GitHub suppresses most secondary workflow triggers from GITHUB_TOKEN writes.
After a remote merge the command explicitly dispatches full CI with the
resulting commit SHA. CI checks the requested SHA before building; if the
branch moved, it fails rather than testing another revision. Release accepts
a full successful MAIN push or dispatch, and verifies the exact run evidence.
A successful dispatch only means requested, not passed. If dispatch fails
after a successful merge, the report records the merge SHA and error; request
a fresh full build, do not repeat the merge.

### Results

The run retains command.json and operation evidence for 30 days. An issue/PR
comment links to the run; it does not include arbitrary process output.
Submit commands one at a time, because GitHub concurrency may replace a
pending run. Do not rerun mutating command events; submit a new request.
The workflow must first exist on MAIN before comment triggering works.

The command grammar above is the implemented interface. A future root job request needs a reviewed contract; it is not interpreted as shell or as an existing remote command.

## Branch cleanup

The explicit cleanup also removes verified parentless `runs/<id>-<attempt>` refs whose native record timestamp is older than 30 days. Recent, protected, active and ambiguous refs are retained. The legacy `run` branch is preserved. Ordinary publication does not scan or prune run history.

### Purpose

Remove completed topic branches without losing unmerged commits. Squash merges
do not preserve the source commit as an ancestor of DEV; use GitHub PR merge
evidence for the exact current branch head instead.

| Situation | Decision |
| --- | --- |
| MAIN, DEV, default or protected branch | Keep |
| Generated build, run and gh-pages branches | Keep; content has separate retention |
| Branch used by an open PR as source or target | Keep |
| No merged same-repository DEV PR for current head | Keep |
| Current head matches a merged DEV PR | Eligible |

The inventory includes all API pages. Preview is the default, with no mutation.
Apply is a separate explicit command, using an exact Git push lease so a branch
that moved after inspection cannot be deleted. Git authentication must already
be configured (for example via `gh auth setup-git`). Native server protections
remain authoritative. Do not run automatic cleanup on every build.

```bash
python -m ci cleanup --repo brainboxemb/exp.2026-019.cbpf-build
python -m ci cleanup --repo brainboxemb/exp.2026-019.cbpf-build --apply
```

The report and events under build/commands/ record each branch, SHA, PR, decision,
actual deletion status and duration. An open PR created after the inventory
is not locked by a Git lease; do not run cleanup concurrently with creating
PRs for completed branches. The policy assumes DEV is not rewritten.

Tests exercise mocked GitHub records and a local bare Git remote, including
an attempted deletion of an advanced branch. There is no separate hosted job.

## Reusing build output

A build and a later distribution action are different operations. The
distribution action should consume already built and tested wheel files,
not start another build.

```mermaid
flowchart LR
    A[Full build and tests] --> B[Wheels + run.json + hashes]
    B --> C[Check source revision, clean checkout and full success]
    C --> D[Copy existing wheels and verify hashes]
    D --> E[Staged output + stage.json]
```

The build recorder inventories actual wheels with SHA-256 and size.
The explicit stage command takes a trusted run directory, checks the exact
expected revision, clean initial source checkout, complete passing task
results and wheel manifest. It stages one wheel per package and the original
run report. An existing output directory is not overwritten. A failed
verification leaves no staged directory.

```bash
python -m ci stage --source build/runs/RUN_ID-ATTEMPT --revision COMMIT_SHA --output build/staged
```

The same command works on extracted retained artifacts. It does not invoke
pip, build or tests, and does not publish to PyPI or GitHub Releases. The
promotion PR runs it as a small real-output smoke test. No test result is
reused to waive required CI checks; the required permanent MAIN build still
runs. Hashes detect accidental damage, not authenticity. Use only a trusted
producer and isolated checkout; the initial cleanliness check is not a
concurrent working-tree lock. This is the first local staging slice, not a
distributed cache or release service.

## Release preparation

### Purpose

A release makes an already verified product version available to users. It is not the same operation as a pull request, promotion or documentation build. Never start a new software build just to distribute a verified artifact.

```mermaid
flowchart TD
    A[DEV verified] --> B[Promotion PR]
    B --> C[MAIN merge commit]
    C --> D[Permanent MAIN build]
    D --> E[Retained wheels and evidence]
    E --> F[Validate exact revision and hashes]
    F --> G[Draft GitHub release]
    G --> H[Review and publish]
```

### Intended release contract

- Source: a successful full MAIN CI run (push or explicitly dispatched after a remote merge), not a feature PR artifact.
- Identity: an explicit version tag tied to the exact MAIN commit. A tag must not be moved or reused for a different commit.
- Inputs: both versioned wheels, successful full-build evidence, hashes and release notes.
- Distribution: create a draft GitHub Release from the verified retained files; publish explicitly after checking the version, commit and assets.
- Evidence: keep the producer run ID and attempt, commit SHA, artifact names, checksums and release URL.
- Failure: refuse stale, partial, failed or mismatched evidence. Do not rebuild silently if the retained artifact is missing or expired.

### Repository-local release command

The command downloads the report and product groups from the named successful
permanent MAIN CI run (or the legacy single artifact), using GitHub CLI, verifies its source run, attempt and revision, stages the existing
wheels and checks that the tag matches the library wheel's actual version.
It records the source and checksums in `release.json`. Preparation is local:
no tag, release or GitHub mutation is created.

```bash
python -m ci release --repo OWNER/REPO --run RUN_ID --attempt 1 \
  --revision MAIN_SHA --tag v0.1.0 --output build/release-v0.1.0
```

For a draft, first create the version tag at the exact verified commit
(GitHub or Git CLI). Never move an existing tag. With a reviewed notes file,
use a new output directory and add `--draft --notes RELEASE_NOTES.md`.
The command checks the existing tag's target, then uses native
`gh release create --verify-tag --draft` with the two wheels and provenance
reports. Publish the draft explicitly in GitHub Releases after review.
The command does not create tags or publish releases.

### Website alternative

1. Select the successful full **push** or **workflow_dispatch** run for the exact MAIN revision in GitHub Actions.
2. Download its build-report and build-products artifacts into the same empty directory (or its older build-evidence artifact) and extract them. Verify the run and attempt identity.
3. Run `python -m ci stage --source EXTRACTED --revision MAIN_SHA --output build/release-stage`.
4. Review the staged wheel versions, checksums and original run report.
5. In GitHub Releases, use **Draft a new release**, choose the verified existing version tag, add notes and upload the verified wheel files and evidence.
6. Review before publishing. Do not use the mutable current branch as an unverified substitute for the intended commit.

No public release is created during ordinary CI. The release command is
tested using mocked GitHub reads/writes and actual local wheel staging.


## Run the tests

Use the relevant target for a normal build and test. For a focused check after preparation:

```bash
python -m pytest -c ci/pyproject.toml ci/tests/planning/test_targets.py -q --tb=short
python -m pytest -c ci/pyproject.toml ci/tests
python -m behave ci/features
python -m pytest tests
```

CI tests live in ci/tests/. They are grouped by responsibility. Behave scenarios in ci/features/build.feature exercise the planner and executor. The consumer tests live in tests/. Read the relevant test's docstring and assertions instead of a separate list of tests. Test names and requirement IDs can be found with git grep or the navigation index.

Run the existing full build before promotion. It builds both wheels, runs the selected tests and checks the MkDocs site in strict mode. Inspect the actual JUnit result for a test; a requirement link in the navigation index is not evidence that the test passed. Tests that use mocks or a local Git remote do not prove that hosted publication or Pages deployment works. Record exact candidate and integrated run IDs, source SHAs and results in the PR review.

## Reports and timing

After extracting run evidence:

```bash
python -m ci report --kind build --output RUN_DIR
python -m ci report --kind command --output RUN_DIR
python -m ci benchmark --repeat 3
```

Prepare tools before benchmarking. Compare one and two workers on the same clean revision and runner, alternate the order and retain all samples. Only calculate the median for a complete passing comparison. This measures warm execution, not runner queue time. Use /ci timing RUN ATTEMPT for actual hosted job and step durations. Normal PRs do not benchmark.

## Publication and recovery

For the branch and artifact layout, read [publication](architecture/publication.md). The publisher runs on trusted MAIN after native CI completes. A repository administrator enables Settings → Pages → Source: GitHub Actions. The publisher does not change this setting.

If a publication was missed or failed, use Actions → Publication → Run workflow (MAIN). Choose publish with the exact successful run ID and attempt. To redeploy the existing website snapshot without downloading producer artifacts or building again, choose redeploy. Verify storage and Pages deployment separately.
