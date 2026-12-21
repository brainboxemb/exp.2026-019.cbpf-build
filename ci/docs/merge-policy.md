# Merge policy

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

The command selects the method, checks PR state and the named CI job, binds the API merge to the observed head SHA, and retains a decision/result log. Dry-run performs no write. It never uses admin bypass or deletes branches. Branch deletion is a separate [cleanup command](branch-cleanup.md).

This is a repository-local command, not server-side enforcement: other GitHub clients can bypass it without rulesets. The expected head guard does not lock the target branch. Native GitHub protections, if configured later, remain authoritative. There is no automatic promotion.

For the exact steps in the GitHub website, terminal or agent connector, see [development workflow](agent-workflow.md). Promotion is not a release; see [release procedure](release.md).
