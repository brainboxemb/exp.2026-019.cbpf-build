# Release procedure

## Purpose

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

## Intended release contract

- Source: a successful permanent MAIN push run, not a feature PR artifact.
- Identity: an explicit version tag tied to the exact MAIN commit. A tag must not be moved or reused for a different commit.
- Inputs: both versioned wheels, successful full-build evidence, hashes and release notes.
- Distribution: create a draft GitHub Release from the verified retained files; publish explicitly after checking the version, commit and assets.
- Evidence: keep the producer run ID and attempt, commit SHA, artifact names, checksums and release URL.
- Failure: refuse stale, partial, failed or mismatched evidence. Do not rebuild silently if the retained artifact is missing or expired.

## Current implementation

The existing `stage` command verifies and copies both wheels from a trusted retained build without rebuilding. This behavior was tested in the first MAIN promotion. The automatic GitHub release command and its end-to-end verification are not implemented yet.

Manual development procedure for the current experiment:

1. Select the successful **push** run for the exact MAIN revision in GitHub Actions.
2. Download its build-evidence artifact and extract it. Verify the run and attempt identity.
3. Run `python -m ci stage --source EXTRACTED/run --revision MAIN_SHA --output ci/_output/release-stage`.
4. Review the staged wheel versions, checksums and original run report.
5. In GitHub Releases, use **Draft a new release**, choose the explicit version tag and exact MAIN target, add notes and upload the verified wheel files and evidence.
6. Review before publishing. Do not use the mutable current branch as an unverified substitute for the intended commit.

The desired next increment is a small explicit release command using GitHub CLI and the existing staging function, with mock-based tests and no separate release service. No public release is created as part of this documentation change.
