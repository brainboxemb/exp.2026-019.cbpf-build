# Branch cleanup

## Purpose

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
