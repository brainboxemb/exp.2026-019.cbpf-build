"""Real native commands for this repository's two Python packages."""

import json
import sys
from time import perf_counter
from pathlib import Path, PurePosixPath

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


def selected_test(root: Path, selector: str) -> Task:
    """Validate a native test selector within the CI tool's source test trees.

    Implements project-02.
    """
    if not selector or any(c in selector for c in ("\\", "\n", "\r", "\x00")):
        raise ValueError("Invalid test selector")
    if selector.startswith("ci/tests/") or selector == "ci/tests":
        path, separator, node = selector.partition("::")
        task, directory = Task.CI_UNIT, "ci/tests"
        if separator and not node:
            raise ValueError("Missing pytest node ID")
        suffix = ".py"
    elif selector.startswith("ci/features/") or selector == "ci/features":
        path, separator, line = selector.partition(":")
        task, directory = Task.CI_BDD, "ci/features"
        if separator and (not line.isdecimal() or int(line) < 1):
            raise ValueError("Expected a positive feature line number")
        suffix = ".feature"
    else:
        raise ValueError("Select a test under ci/tests or ci/features")
    relative = PurePosixPath(path)
    if ".." in relative.parts or relative.is_absolute():
        raise ValueError("Test selector must stay inside its test directory")
    actual = (root / path).resolve()
    if not actual.is_relative_to(root.resolve()) or not actual.is_relative_to((root / directory).resolve()):
        raise ValueError("Test selector escapes its test directory")
    if not ((actual.is_dir() and not separator)
            or (actual.is_file() and actual.suffix == suffix)):
        raise ValueError("Test selector must name an existing test file or directory")
    return task


def focused_command(root: Path, output: Path, selector: str) -> tuple[Task, tuple[str, ...]]:
    """Replace only the selected native runner's positional test path."""
    task = selected_test(root, selector)
    original = "ci/tests" if task == Task.CI_UNIT else "ci/features"
    return task, tuple(selector if part == original else part
                       for part in commands(output)[task])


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
