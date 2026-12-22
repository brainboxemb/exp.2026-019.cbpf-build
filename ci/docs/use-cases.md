---
kind: use-cases
component: ci
purpose: "What developers, repository owners and agents need to accomplish with the CI tool."
---

# CI tool use cases

These cases describe the tool from the user's side: the goal, the action and the result. They are the basis for system requirements. Architecture describes how modules provide that behavior; tests check individual scenarios.

## Development

### UC-01 — Build and test locally

- **User:** Developer.
- **Goal:** Check a change before opening a PR.
- **Action:** From a checkout, select the CI package, the example library or the full build.
- **Result:** Only the selected build and test tasks run. The developer can inspect the result, wheels and logs locally.
- **Failure:** A failed test fails the build. Dependent tasks are blocked; independent work may finish. Nothing is published to GitHub.
- **Commands:** [Build locally](operations.md#build-locally).

### UC-02 — Check a pull request to DEV

- **User:** Developer or agent.
- **Goal:** Know whether a change is ready to merge without rebuilding unrelated software.
- **Action:** Open or update a topic PR to DEV.
- **Result:** A library-only change checks the library; a CI website-only change builds HTML; a README-only change requires no build tasks. A CI implementation change checks both packages.
- **Alternative:** If the build policy changed or Git comparison cannot be verified, run full verification without publishing products.
- **Failure:** Do not merge a failed candidate. Keep the report and available diagnostics.
- **Commands:** [Make a pull request](operations.md#make-a-pull-request).

### UC-03 — Integrate a change into DEV

- **User:** Repository maintainer.
- **Goal:** Make a verified change available on DEV.
- **Action:** Squash-merge the passing topic PR and verify the resulting DEV commit.
- **Result:** Full CI runs on DEV. On success, the publisher can update the DEV build, navigation index and website, preserving MAIN output.
- **Failure:** Keep the last good published DEV build if verification fails. A passing PR does not replace the integrated check.
- **Commands:** [Make a pull request](operations.md#make-a-pull-request).

### UC-04 — Promote DEV to MAIN

- **User:** Repository maintainer.
- **Goal:** Make a verified DEV revision available as MAIN.
- **Action:** Open a DEV-to-MAIN PR, verify it, merge using a merge commit and verify the resulting MAIN commit.
- **Result:** The promotion candidate runs full checks and verifies that its wheels can be reused. It does not publish. Successful integrated MAIN verification permits MAIN publication.
- **Failure:** Do not merge a failed or stale candidate. If the integrated build fails, retain the previous published MAIN output.
- **Commands:** [Make a pull request](operations.md#make-a-pull-request).

## Documentation and navigation

### UC-05 — Generate HTML without building software

- **User:** Documentation author.
- **Goal:** Check or render a documentation change independently.
- **Action:** Select the docs target.
- **Result:** MkDocs builds the site without wheel builds or software tests.
- **Failure:** Broken documentation fails the task.
- **Commands:** [Build locally](operations.md#build-locally).

### UC-06 — Find code, requirements and tests without a checkout

- **User:** Developer or agent working through GitHub.
- **Goal:** Find only the source and tests needed for a change.
- **Action:** Open the index on doc/dev or doc/main, check its source revision and follow the relevant entries to original files.
- **Result:** The user finds the relevant source, requirements and test links at an identified commit without downloading the repository.
- **Alternative:** If the index is missing or stale, read the source directly. Request a context-only build to refresh the index without software builds, tests or HTML.
- **Commands:** [Find a requirement, code or test](operations.md#find-a-requirement-code-or-test).

## Publication and diagnosis

### UC-07 — Preview a PR without affecting DEV or MAIN

- **User:** Repository owner.
- **Goal:** Review a report, HTML site or full build for an open DEV PR.
- **Precondition:** A successful, current PR run has recorded an eligible TEST publication target.
- **Action:** Request publication of that exact run and attempt.
- **Result:** Only that PR's TEST website directory is updated. The permanent build output is unchanged.
- **Failure:** Refuse publication if the run or PR is no longer eligible.
- **Commands:** [Publication and recovery](operations.md#publication-and-recovery).
- **Boundary:** The normal PR target has no TEST publication intent. This case does not define a new way to start a TEST candidate.

### UC-08 — Diagnose a failed or repeated CI run

- **User:** Developer or maintainer.
- **Goal:** Find what failed and distinguish the original run from its retries.
- **Action:** Open the exact GitHub run and attempt. Inspect its summary and retained diagnostics.
- **Result:** See task results, test counts, revision and timings. Each completed same-repository CI attempt has its own compact run record [partial CR-042].
- **Failure:** If evidence is absent, report it as unavailable. Do not treat missing tests as passing.
- **Commands:** [Reports and timing](operations.md#reports-and-timing).

### UC-09 — Recover publication without rebuilding

- **User:** Repository owner.
- **Goal:** Restore missing publication after a failed or missed publication job.
- **Action:** Publish an exact retained run and attempt, or redeploy the existing website snapshot.
- **Result:** Reuse verified artifacts or the existing gh-pages tree. Report branch writes and Pages deployment separately.
- **Failure:** Reject stale, expired or invalid output. Do not rebuild automatically.
- **Commands:** [Publication and recovery](operations.md#publication-and-recovery).

## Maintenance and distribution

### UC-10 — Run a CI command remotely

- **User:** Repository owner.
- **Goal:** Start a build or maintenance operation without a local checkout.
- **Action:** Submit a supported /ci command or use the CI commands workflow.
- **Result:** The operation uses trusted MAIN code. A build request identifies the intended branch and exact revision; its eventual CI result is checked separately.
- **Failure:** Reject invalid or unauthorized commands without executing them.
- **Commands:** [Remote commands](operations.md#remote-commands).

### UC-11 — Remove obsolete branches

- **User:** Repository owner.
- **Goal:** Remove merged topic branches and expired run records without losing active work.
- **Action:** Preview cleanup, inspect the decisions, then apply.
- **Result:** Remove only eligible branches. Retain protected branches, open PR branches, unmerged work and recent or unverifiable run records.
- **Failure:** A branch that changed since inspection must not be deleted.
- **Commands:** [Clean up branches](operations.md#clean-up-branches).

### UC-12 — Reuse a build or prepare a release

- **User:** Maintainer or release owner.
- **Goal:** Use existing verified wheels instead of building them again.
- **Action:** Stage an exact successful build, or prepare a release from the verified MAIN run for the version commit.
- **Result:** Verified wheels and provenance are copied into a new output directory. Release preparation does not create a release. An explicit draft request requires an existing matching tag and release notes.
- **Failure:** Refuse missing evidence, incorrect revisions, invalid hashes or an invalid release tag. Do not silently rebuild.
- **Commands:** [Reuse a build](operations.md#reuse-a-build), [Prepare a release](operations.md#prepare-a-release).

## Requirements

See [system requirements](requirements/system.yml) for the existing system contracts. The cases above also expose behavior that still needs explicit system requirements. A use case is not evidence that the whole flow was tested.
