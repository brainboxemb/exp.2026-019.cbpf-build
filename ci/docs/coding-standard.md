---
kind: guide
component: ci
purpose: "Python style, design and automated quality checks."
---

# Python coding standard

- Target Python 3.12. Follow [PEP 8](https://peps.python.org/pep-0008/) and [PEP 257](https://peps.python.org/pep-0257/); use Google-style public docstrings, with the module description in the YAML purpose only. The shared documentation header API is linked from `ci/docs/api.yml`. Document meaningful contracts, not merely the existence of a docstring.
- Use four spaces, descriptive snake_case names, PascalCase classes, type hints for public interfaces and a preferred line width of 100. Ruff sorts imports and formats source. Long strings and docstrings are not a hard line-length failure.
- Keep functional packages and cohesive modules; separate decisions from I/O. Prefer explicit data models where they simplify contracts. Avoid unused code, duplicate logic, unnecessary abstractions and broad exception handling.
- Preserve test assertions, contract annotations and source metadata when formatting. Do not apply unsafe automatic fixes or blanket suppressions.
- Ruff checks E, F, I, UP, B and SIM rules, except E501 (preferred rather than mandatory width). Configure the rules once in ci/pyproject.toml. No separate formatter or static type checker is required.

## Commands

From the repository root, install the pinned development requirements and run:

```sh
python -m pip install -r ci/requirements-dev.txt
python -m ruff check --config ci/pyproject.toml ci
python -m ruff format --check --config ci/pyproject.toml ci
```

To correct safe lint fixes and format, use:

```sh
python -m ruff check --fix --config ci/pyproject.toml ci
python -m ruff format --config ci/pyproject.toml ci
```

Review the diff, run the existing tests and verify generated context. The native ci-lint workflow checks the CI tool and its Python tests; it never edits source or installs a runtime dependency. The standard PR, DEV and MAIN jobs all include ci-lint. Explicit custom jobs and explicit workflow selections run only the workflows they name. The consumer's lint configuration is independent.
