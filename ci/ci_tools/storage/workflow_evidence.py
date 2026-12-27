"""
---
kind: implementation
component: workflow-evidence
purpose: >-
  Read workflow start and exit markers and check which output paths belong to each workflow.
context:
  architecture: ci/docs/architecture/job.md
  requirements: ci/docs/design/job.yml
---
"""

import re
from pathlib import Path, PurePosixPath

from .evidence import relative_path, safe_file

_PAYLOAD_ROOTS = {"tests", "products", "documentation", "context"}


def validate_workflow_results(names: list[str], results: dict) -> dict:
    """Check workflow names, exit codes and output paths; reject overlapping paths."""
    if not isinstance(results, dict) or not set(results) <= set(names):
        raise ValueError("Invalid workflow result names")
    owned: list[PurePosixPath] = []
    for result in results.values():
        if not isinstance(result, dict) or set(result) != {"exit_code", "paths"}:
            raise ValueError("Invalid workflow result")
        code, paths = result["exit_code"], result["paths"]
        if code is not None and (type(code) is not int or not 0 <= code <= 255):
            raise ValueError("Invalid workflow exit code")
        if not isinstance(paths, list) or any(not isinstance(p, str) for p in paths):
            raise ValueError("Invalid workflow output paths")
        for value in paths:
            path = relative_path(value)
            if path.parts[0] not in _PAYLOAD_ROOTS or any(
                path == previous or path in previous.parents or previous in path.parents
                for previous in owned
            ):
                raise ValueError("Overlapping or reserved workflow output path")
            owned.append(path)
    return results


def read_workflow_results(output: Path, names: list[str]) -> dict:
    """Read workflow marker files. A missing marker does not mean the workflow passed.

    Implements job-05.
    """
    directory = output / "reports/workflows"
    if directory.is_symlink():
        raise ValueError("Invalid workflow evidence directory")
    if not directory.exists():
        return {}
    if not directory.is_dir():
        raise ValueError("Invalid workflow evidence directory")
    results = {}
    for marker in sorted(directory.iterdir()):
        name = marker.stem
        if (
            marker.suffix != ".txt"
            or name not in names
            or not re.fullmatch(r"[a-z][a-z0-9-]*", name)
        ):
            raise ValueError("Unexpected workflow marker")
        lines = (
            safe_file(output, f"reports/workflows/{marker.name}")
            .read_text(encoding="utf-8")
            .splitlines()
        )
        if not lines or lines[0] != "started":
            raise ValueError("Invalid workflow start marker")
        code = None
        if lines[-1].startswith("exit="):
            value = lines.pop().removeprefix("exit=")
            if not re.fullmatch(r"[0-9]+", value):
                raise ValueError("Invalid workflow exit marker")
            code = int(value)
        results[name] = {"exit_code": code, "paths": [line for line in lines[1:] if line]}
    return validate_workflow_results(names, results)
