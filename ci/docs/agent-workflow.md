# Development workflow for developers and agents

## Purpose

Use GitHub pull requests as the development boundary. The same procedure applies to a human using the GitHub website, a terminal agent with GitHub CLI, or an agent with a GitHub connector. GitHub hosts the branches, PRs and CI results; repository-local Python owns the build, selection, merge policy and cleanup decisions.

## Normal change: topic branch to DEV

| Step | GitHub website | Terminal / agent |
| --- | --- | --- |
| 1. Start | Open DEV and create a topic branch from it | `git switch dev && git pull --ff-only && git switch -c feature/example` |
| 2. Implement | Edit the topic branch | Read AGENTS.md; modify only relevant files; add tests |
| 3. Test | Inspect candidate CI when available | `python -m ci --scope ci --prepare` or the appropriate scope |
| 4. Open PR | Pull requests → New pull request; base DEV, compare topic | `gh pr create --base dev --head feature/example --title "Describe change" --body "Purpose, changes and tests"` |
| 5. Verify | PR Checks → Build and test; inspect run logs and evidence artifact | `gh pr checks PR_NUMBER`; inspect actual run and artifact |
| 6. Merge | Select **Squash and merge** | `python -m ci merge PR_NUMBER --repo OWNER/REPO` |
| 7. Confirm | Actions → successful DEV push build | Confirm the integrated SHA and its successful push run |
| 8. Cleanup | Delete merged topic branch if unchanged and no open PR uses it | `python -m ci cleanup --repo OWNER/REPO`; then `--apply` |

For a connector-based agent, use the native repository operations to read DEV, create the topic branch, commit changes, create the PR, inspect its exact head and check results, and squash-merge with an expected-head guard. Do not claim that a local shell command ran if the connector performed the equivalent operation. If a capability is unavailable, state that rather than bypassing safeguards.

## Promotion: DEV to MAIN

1. Confirm the latest DEV push build passed.
2. Open a PR with base MAIN and compare DEV; do not make a separate promotion topic branch.
3. Check the full candidate build, including artifact staging, and record its run.
4. Choose **Create a merge commit** in GitHub or use the same local merge command. Never squash DEV into MAIN.
5. Check the permanent MAIN push build and record its exact commit. Release is a separate operation; see [release procedure](release.md).

```bash
gh pr create --base main --head dev --title "Promote DEV to MAIN" --body "Verified DEV revision and evidence"
python -m ci merge PR_NUMBER --repo OWNER/REPO --dry-run
python -m ci merge PR_NUMBER --repo OWNER/REPO
```

## Agent operating contract

Read the repository instructions and relevant code first. Use the existing planner and native test tools; do not invent another build path. A change to CI code requires tests of the real behavior with stubs or mocks. Preserve failed run evidence, fix the cause, and repeat only the necessary checks. Do not infer success from a queued run or a successful unrelated commit. Record the PR, head SHA, test counts and permanent branch run before reporting completion. Keep MAIN and DEV; never force-push them. Branch cleanup is a separate operation. A release must have a verified MAIN source and exact build provenance.

The merge command is the preferred terminal route. Website merges and connector merges must follow the same policy; the command is not server-side enforcement. Do not add a separate merge bot.

## Remote agent invocation

An agent without shell access uses [remote commands](remote-commands.md) by placing an owner-authored `/ci ...` comment. Read the resulting Actions run and command evidence. A build or post-merge verification request is asynchronous in GitHub; its command success does not prove that the separately dispatched CI run passed. Verify the exact target revision before reporting success.
