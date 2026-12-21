# Reusing build output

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
