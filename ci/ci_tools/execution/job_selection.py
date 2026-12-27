"""
---
kind: implementation
component: job
purpose: >-
  Parse workflow names and test selectors from the command line.
  Reject duplicate names, unknown selectors and paths outside the test directories.
context:
  architecture: ci/docs/architecture/job.md
  requirements: ci/docs/design/job.yml
---
"""

import re

TEST_SELECTORS = {
    "PYTEST_SELECTION": ("ci-pytest", "ci/tests"),
    "BEHAVE_SELECTION": ("ci-behave", "ci/features"),
    "LIBRARY_SELECTION": ("library-pytest", "tests"),
}


def parse_selection(selection: str) -> tuple[list[str], dict[str, str]]:
    """Parse workflow names and test arguments without reading files or running commands.

    Implements job-04.

    Args:
        selection: Whitespace-separated unique workflow stems and optional
            KEY=VALUE test selectors, at most 512 characters on one line.

    Returns:
        Workflow names in supplied order and effective test parameters,
        including defaults for selected test workflows.

    Raises:
        ValueError: Missing or duplicate workflow names, unknown or duplicate
            selectors, a selector without its workflow, or a test path outside
            its permitted root.

    Each selector is one native test argument, not shell text or extra options.
    File existence is checked later when resolving the selected workflows.
    """
    if len(selection) > 512 or "\n" in selection or "\r" in selection:
        raise ValueError("Expected one short workflow selection")
    names = []
    supplied = {}
    for token in selection.split():
        key, separator, value = token.partition("=")
        if not separator:
            if key == "custom" or not re.fullmatch(r"[a-z][a-z0-9-]*", key) or key in names:
                raise ValueError("Select unique workflow names")
            names.append(key)
            continue
        if key not in TEST_SELECTORS or key in supplied:
            raise ValueError("Unknown or duplicate test selector")
        root = TEST_SELECTORS[key][1]
        # Pass the selector as one test argument, not as options or shell code.
        if not re.fullmatch(r"[A-Za-z0-9_./:\[\],=+-]+", value):
            raise ValueError("Invalid test selector")
        path = value.split(":", 1)[0]
        if (path != root and not path.startswith(root + "/")) or any(
            part in ("", ".", "..") for part in path.split("/")
        ):
            raise ValueError("Test selector must stay in its test directory")
        supplied[key] = value
    if not names:
        raise ValueError("Select at least one workflow")
    if any(TEST_SELECTORS[key][0] not in names for key in supplied):
        raise ValueError("Test selector requires its workflow")
    return names, {
        key: supplied.get(key, root)
        for key, (workflow, root) in TEST_SELECTORS.items()
        if workflow in names
    }
