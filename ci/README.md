# CI tool

The installable package is `ci_tools` (flat setuptools layout); `python -m ci` is the small checkout entry point. Run commands from the repository root with Python 3.12.

```bash
python -m pip install -r ci/requirements-config.txt
python -m ci --help
```

No wheel is required to use the tool from source. For development, run the direct pytest and Behave commands in root `CLAUDE.md`. Standard jobs in ci/jobs/ and explicit custom job.pr.yml/job.dev.yml select native workflows in .woodpecker/. MAIN always uses ci/jobs/main.yml. The example library has an independent package and test suite.

Read the [system requirements](docs/requirements/system.yml), [architecture](docs/architecture.md) and [operations](docs/operations.md) for behavior, design and commands. See the [API](docs/api.yml) for command and Python interfaces; tests own test cases. Change requests live in [docs/changes/](docs/changes/). Git retains superseded documents.
