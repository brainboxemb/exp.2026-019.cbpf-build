# Python build tooling

The installable package is `ci_tools` (flat setuptools layout); `python -m ci` is the small checkout entry point. Run commands from the repository root with Python 3.12.

```bash
python -m pip install -r ci/requirements-config.txt
python -m ci build ci --prepare
python -m ci build library --prepare
python -m ci build docs --prepare
```

The root `build.yml` defines the named targets. The example library has an independent package and test suite.

Read the [architecture](docs/architecture.md), [operations](docs/operations.md), [verification specification](docs/verification.md) and [storage contract](docs/storage.md) for current behavior. API descriptions come from Python source. Change requests live in [docs/changes/](docs/changes/index.md). Git retains superseded documents.
