# Merge policy

| Source | Target | Method |
| --- | --- | --- |
| Topic branch | dev | Squash merge |
| dev (same repository) | main | Merge commit |

Use pull requests. The CI route check rejects direct topic PRs to MAIN and MAIN-to-DEV PRs. The expected method is represented in the policy module and tested. A PR status check cannot guarantee which merge button is chosen later.

## Native GitHub enforcement

In Settings → Rules → Rulesets, configure two active branch rulesets:

- Target `dev`: require pull request; allowed merge methods: squash only.
- Target `main`: require pull request; allowed merge methods: merge only.
- Both: require the `Build and test` check, prohibit force pushes and deletion. Keep bypass empty unless explicitly approved. Do not require linear history on MAIN.

Repository-wide merge and squash methods must both be enabled. The GitHub connector cannot set repository rulesets; activation is a manual repository-admin operation. Until activated, the merge method is a working agreement, not enforced protection. Do not create a custom merge bot.

The first bootstrap PR establishes the build check. No automatic publication or promotion is implemented.
