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

## Classes

- Use classes for jobs, repository operations, storage, publication, reports and documentation generation. Keep the data and methods for one operation together.
- Prefer composition over inheritance. Pass required inputs to the constructor; keep run-specific data on that instance. Do not share mutable run data between objects.
- Use small standalone functions for simple calculations, parsing and CLI entry points. Do not create a class just to group static methods.
- Define fixed application choices once in a named type. Do not scatter filename lists and historical exceptions through business logic. Keep historical report data separate from executable configuration; validate the data format rather than accumulating names from earlier versions.
- Keep existing command-line and file formats stable during a refactor. Use existing regression tests and test separate instances for accidental shared state.

## Comments and docstrings

- Write normal engineering English. Name the file, argument, command or result you mean. Explain what happens, why a check is needed, and what happens on failure.
- Prefer short, direct sentences. Do not describe a function as owning a contract, retaining evidence or coordinating a producer when it reads a file, checks a SHA or runs a command. Use real technical terms when they are precise, such as Git ref, checksum and JUnit.
- Do not repeat the Python statement in a comment. Explain a non-obvious choice, a restriction or a failure case. Remove comments that add no information.
- Start a module purpose or function docstring with what it actually does. Document inputs, outputs and side effects where they are not obvious. Keep required YAML fields and `Implements` / test requirement IDs unchanged.
- Example: `# A failed export must not mutate the ref.` becomes `# If copying files for Pages fails, leave the remote branch unchanged.`
- Check the wording during code review. Passing Ruff and the documentation checks does not make unclear prose acceptable.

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
