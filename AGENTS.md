# Engineering agreements

For targeted navigation without checkout, start at `catalog.yml` on `doc/dev` or `doc/main`; check `manifest.yml` against the intended source revision. In a local working tree, use `python -m ci context` and open `build/context/catalog.yml`; see [operations](ci/docs/operations.md#local-engineering-context). Do not build HTML just to find source.

Read [architecture](ci/docs/architecture.md), [operations](ci/docs/operations.md) and the applicable [verification case](ci/docs/verification.md) before changing behavior.

- Keep the independently buildable root library and CI package. Use the existing flat setuptools layout of `ci/ci_tools/`; the root entry point remains small.
- Root `build.yml` owns permanent build policy. GitHub workflows own triggers, runners and permissions. Do not invent a `job.yml` interface without a reviewed change request.
- Maintain one native execution path; use simple Python and native tools. Keep planning separate from I/O. Preserve selected task logs, timings, outcomes and failure evidence.
- Keep source docstrings as the API reference. Explain collaboration in architecture, user actions in operations, test scenarios and expected outcomes in verification. Update them with behavior changes, not afterward. Store actual run observations separately in history. Do not create another overlapping manual.
- Group tests by responsibility. Preserve existing behavior with regressions; add functional tests for changed behavior. Strict documentation generation must pass. Test counts alone do not prove coverage.
- Topic PR to DEV: squash; DEV to MAIN: merge commit. Require green CI for the exact candidate and verify the resulting integrated revision. Use the repository-local merge command or connector equivalent with expected-head guard. Never force-push source branches.
- Keep CI read-only. Privileged commands and publication execute trusted MAIN, never candidate code. Do not evaluate user text as shell.
- Follow the operating manual for cleanup, release provenance and remote commands. Do not silently rebuild or reuse a tag. Do not report queued or unrelated runs as success.
- Measure before optimizing. No extra service or new tooling without a demonstrated need.
