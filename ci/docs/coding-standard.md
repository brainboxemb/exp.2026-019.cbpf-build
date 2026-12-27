---
kind: guide
component: ci
purpose: "Python style, design and automated quality checks."
---

# Python coding standard

- Target Python 3.12. Follow [PEP 8](https://peps.python.org/pep-0008/) and [PEP 257](https://peps.python.org/pep-0257/); use Google-style public docstrings, with a YAML-only module header followed, where useful, by a plain-English file overview. The shared documentation header API is linked from `ci/docs/api.yml`. Document meaningful contracts, not merely the existence of a docstring.
- Use four spaces, descriptive snake_case names, PascalCase classes, type hints for public interfaces and a preferred line width of 100. Ruff sorts imports and formats source. Long strings and docstrings are not a hard line-length failure.
- Keep functional packages and cohesive modules; separate decisions from I/O. Prefer existing standard-library and project components to custom implementations. Keep CLI argument handling separate from application operations. Prefer explicit data models where they simplify contracts. Avoid unused code, duplicate logic, unnecessary abstractions and broad exception handling.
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
- Keep the YAML header as navigation metadata. Below it, explain what the file does, when it is used, how to call it and its main responsibilities. For test files, explain the subject, test setup and simulated services.
- Explain what a class instance represents, required constructor inputs, its usage and owned state or resources. For public functions and methods, explain purpose, inputs, result, relevant exceptions and side effects. Use Google-style Args, Returns and Raises where useful.
- Every test docstring explains a concrete scenario, not just its name or requirement. Keep the short purpose and existing requirement ID prefix on the first line. Follow it with actual starting conditions, the action and expected observable result. Name relevant values, files and simulated failures. For parameterized cases, explain what varies and how the expected result depends on it. Do not claim behavior that the assertions do not check.
- Keep YAML fields and `Implements` / test requirement IDs unchanged. Do not add a software test or lint rule solely to enforce documentation prose.

Example (illustrates the format, not a CI feature):

```python
def test_discount():
    """Check that a 20% discount is subtracted from the original price.

    Scenario:
    - Given a product priced at EUR 100 and a discount of 20%.
    - Call the discount calculation.
    - Expect the returned price to be EUR 80.
    """
    assert discounted_price(100, 20) == 80
```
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
