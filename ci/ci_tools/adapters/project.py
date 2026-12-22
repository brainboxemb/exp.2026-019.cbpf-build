"""Real native commands for this repository's two Python packages.

---
kind: implementation
component: project
purpose: "Real native commands for this repository's two Python packages."
context:
  architecture: ci/docs/architecture/execution.md
  requirements: ci/docs/requirements/project.yml
---
"""

import json
import sys
from time import perf_counter
from pathlib import Path

from ..model import Task
from ..adapters.process import run_process


def commands(output: Path) -> dict[Task, tuple[str, ...]]:
    """Map selected tasks to native Python build, test and documentation tools."""
    python = sys.executable
    return {
        Task.CI_BUILD: (python, "-m", "build", "--wheel", "--no-isolation",
                        "--outdir", str(output / "products/ci"), "ci"),
        Task.CI_UNIT: (python, "-m", "pytest", "-q", "-c", "ci/pyproject.toml", "ci/tests",
                       "--junitxml", str(output / "tests/ci-unit.xml")),
        Task.CI_BDD: (python, "-m", "behave", "ci/features", "--junit",
                      "--junit-directory", str(output / "tests/behave")),
        Task.LIBRARY_BUILD: (python, "-m", "build", "--wheel", "--no-isolation",
                             "--outdir", str(output / "products/library"), "."),
        Task.LIBRARY_TEST: (python, "-m", "pytest", "-q", "tests",
                            "--junitxml", str(output / "tests/library-test.xml")),
        Task.DOCS_BUILD: (python, "-m", "mkdocs", "build", "--strict",
                          "--config-file", "ci/mkdocs.yml",
                          "--site-dir", str(output / "documentation")),
    }


def prepare(root: Path, output: Path, *, software: bool = True, docs: bool = True) -> int:
    """Install only the selected tool groups; retain setup timing and exit code."""
    (output / "logs").mkdir(parents=True, exist_ok=True)
    (output / "timing").mkdir(parents=True, exist_ok=True)
    start = perf_counter()
    code = 1
    try:
        requirements = []
        if software:
            requirements.extend(("-r", "ci/requirements-dev.txt"))
        if docs:
            requirements.extend(("-r", "ci/requirements-docs.txt"))
        if not requirements:
            raise ValueError("No tool group selected")
        code = run_process(root, (sys.executable, "-m", "pip", "install",
                           *requirements), output / "logs/setup.log")
        return code
    finally:
        (output / "timing/setup.json").write_text(json.dumps({
            "duration_s": perf_counter() - start, "exit_code": code,
        }, indent=2) + "\n", encoding="utf-8")
