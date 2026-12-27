---
name: write-code-documentation
description: Write or improve Python file comments, class and function docstrings, or test scenario documentation. Use when documenting code or reviewing whether source explanations are understandable. Do not use for changing behavior or writing system requirements.
---

# Write code documentation

Read [Python coding standard](../../../ci/docs/coding-standard.md#comments-and-docstrings). Preserve the YAML metadata and existing requirement IDs.

1. Read the implementation, caller and relevant assertions before writing. Identify the concrete operation, input, result, errors and side effects. Do not infer behavior from a name alone.
2. At the top of a file, explain why it exists, the main use cases, who calls it and how to use it. For tests, explain the setup and which external dependencies are simulated.
3. For classes, explain what an instance represents, what it needs and how to use it. For methods/functions, describe their contract with real argument names, values, results and failure behavior. Explain non-obvious decisions; do not translate code line by line.
4. For tests, use the Scenario format in the coding standard. Describe actual starting conditions, action and expected assertions. Explain parameter variations and mocks. A short purpose is useful for navigation but cannot replace the scenario.
5. Review the prose as an engineer unfamiliar with the code: can they understand how to use the file or what a test proves without reading the whole implementation? Correct unclear terms or unsupported claims. Keep documentation proportional to the complexity; no arbitrary sentence or line quotas.
6. Review the diff to confirm executable statements and test assertions have not changed. For documentation-only changes use applicable Ruff and context checks, not new tests that count comments or docstrings.
