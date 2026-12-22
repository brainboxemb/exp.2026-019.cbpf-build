---
kind: change_request
component: publication
purpose: "Activate independent run-attempt storage and recover missed completion events."
id: CR-052
title: Independent run record storage
status: done
requirements: [sys-02, sys-21, hosted-publication-01, hosted-publication-02, hosted-publication-03, hosted-publication-04, commands-04]
---

# CR 052 — Independent run record storage

## Plan

- Intended behavior: keep one compact record on each `runs/<run-id>-<attempt>` branch. Store successful, failed and cancelled attempts independently of product publication. Recover missing recent attempts with scheduled or owner-requested reconciliation, and recover one exact attempt on demand. No build is repeated.
- Stays the same: read-only CI, 30-day artifact retention and explicit verified run-branch cleanup, fixed trusted code for writes, separate build/context/website storage, legacy run branch untouched. Do not retain raw logs or parameters in Git.
- Levels touched: use cases, system/module requirements, architecture, API, workflow, implementation, tests.
- Affected code: run_history, run_record, snapshot, snapshot_content, hosted_publication, commands/request and dispatcher, existing publication listener.
- Tests: review and execute existing run-record, hosted-publication, snapshot, cleanup and remote command regressions. Add recovery/retention/retry, invalid evidence and idempotence coverage.
- Verification: full source job via the committed job.yml. Activate the tested maintenance revision by guarded fast-forward; activate only the stable publication listener on MAIN (no full product promotion). Record real completed attempts, including a failed attempt, and verify one-file parentless branches and independent legacy storage. Verify automatic reconciliation separately.

## Progress

- Baseline DEV `b9ec9c579c58c7c58d2b897284b618a678e1b02a`. CR-042 implemented per-attempt storage locally but the active MAIN publisher still writes the shared run branch. Recent explicit CI runs exist without publication events; the precise platform trigger cause is not established.
- The previous CI result is [51152210324](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51152210324): 279 pytest tests and 4 Behave scenarios passed.

- Implemented native record identity, shared report validation, one-ref recovery, idempotent writes and verified-evidence preservation. Scheduled recovery uses a separate lock from product publication; the run ref lease handles collisions. Added focused regression tests and workflow contract tests.

## Report

- Candidate source job: [51156181525](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51156181525), `8bc950d45748abc64143cb416909c98c387176da`, 298 pytest tests and 4 Behave scenarios passed (28 s GitHub elapsed); 19 additional pytest cases versus baseline. No wheels, consumer tests or HTML in the candidate job.
- Guarded fast-forward of the active commands ref from 6e166422db56b55bf37d59ff9898c3d423975715 to the passing candidate. MAIN bootstrap `bd772602da16aa5442fd7a411e6a945ff2120864` changes only .github/workflows/publication.yml, not product source. The listener is enabled and checks out the same passing commands revision.
- Explicit recovery of successful PR 65 attempt [51156385771](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51156385771): created runs/51156181525-1, record SHA cf1a4e5a5fbdd238c4fa2884b8e5d3e4b83905c5; downloaded 1,997 report bytes, 302 combined passing test results.
- Explicit recovery of failed PR 64 attempt [51156512849](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51156512849): created runs/51151034465-1 with verified exit code 1 and one failed test. The two refs are independent.
- Live normal completion: MAIN bootstrap triggered the existing normal MAIN CI [51156448953](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51156448953) (32 s, success). Publication [51156574276](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51156574276) used the active candidate and successfully stored runs/51156448953-1 plus the existing eligible build/context/website outputs. The separate Pages deployment job failed; its logs were unavailable from the connector. Storage succeeded; Pages deployment is not claimed.
- Live recovery batch [51156633694](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51156633694): 20 records created in 50.49 s of reconciliation, no errors, 144 unexamined recent candidates remaining. Some older report artifacts were unavailable; their native outcome was retained without invented build results. Recovery writes only run refs.
- Repeating the exact successful attempt [51157070822](https://github.com/brainboxemb/exp.2026-019.cbpf-build/actions/runs/51157070822) succeeded and retained the identical ref SHA. Three sampled real run branches each have exactly one record.json and a commit with zero parents; the legacy run ref remained 86cca8cf7b89c0c3d50382d6b3e73ca4ab455c3a. 23 independent run refs verified after the first batch.
- Updated the permanent command issue [63](https://github.com/brainboxemb/exp.2026-019.cbpf-build/issues/63). Scheduled route and workflow configuration passed source tests; the first native scheduled invocation has not yet been observed. The same reconciliation function has been exercised live.
- Deviation: activated and exercised the fully tested candidate before DEV merge so that the actual hosted results could be recorded in this CR. Only the report changes after the tested executable revision. The source promotion to MAIN remains separate.
- Open risks: native scheduled events can be delayed by GitHub; older-created runs outside the reconciliation window can be recovered explicitly. Existing separate Pages deployment failure is outside run-record storage.
