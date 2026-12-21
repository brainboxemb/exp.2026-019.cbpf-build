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

- Source: a successful full MAIN CI run (push or explicitly dispatched after a remote merge), not a feature PR artifact.
- Identity: an explicit version tag tied to the exact MAIN commit. A tag must not be moved or reused for a different commit.
- Inputs: both versioned wheels, successful full-build evidence, hashes and release notes.
- Distribution: create a draft GitHub Release from the verified retained files; publish explicitly after checking the version, commit and assets.
- Evidence: keep the producer run ID and attempt, commit SHA, artifact names, checksums and release URL.
- Failure: refuse stale, partial, failed or mismatched evidence. Do not rebuild silently if the retained artifact is missing or expired.

## Repository-local release command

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

## Website alternative

1. Select the successful full **push** or **workflow_dispatch** run for the exact MAIN revision in GitHub Actions.
2. Download its build-report and build-products artifacts into the same empty directory (or its older build-evidence artifact) and extract them. Verify the run and attempt identity.
3. Run `python -m ci stage --source EXTRACTED --revision MAIN_SHA --output build/release-stage`.
4. Review the staged wheel versions, checksums and original run report.
5. In GitHub Releases, use **Draft a new release**, choose the verified existing version tag, add notes and upload the verified wheel files and evidence.
6. Review before publishing. Do not use the mutable current branch as an unverified substitute for the intended commit.

No public release is created during ordinary CI. The release command is
tested using mocked GitHub reads/writes and actual local wheel staging.
