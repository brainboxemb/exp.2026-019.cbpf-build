"""Real native commands for this repository's two Python packages."""

import sys
from pathlib import Path

from cbpf_ci.model import Task


def commands(output: Path) -> dict[Task, tuple[str, ...]]:
    """Build real wheels and test both source packages."""
    python = sys.executable
    return {
        Task.CI_BUILD: (python, "-m", "build", "--wheel", "--no-isolation",
                        "--outdir", str(output / "wheels/ci"), "ci"),
        Task.CI_UNIT: (python, "-m", "pytest", "-q", "-c", "ci/pyproject.toml", "ci/tests",
                       "--junitxml", str(output / "ci-unit.xml")),
        Task.CI_BDD: (python, "-m", "behave", "ci/features", "--junit",
                      "--junit-directory", str(output / "bdd")),
        Task.LIBRARY_BUILD: (python, "-m", "build", "--wheel", "--no-isolation",
                             "--outdir", str(output / "wheels/library"), "."),
        Task.LIBRARY_TEST: (python, "-m", "pytest", "-q", "tests",
                            "--junitxml", str(output / "library-test.xml")),
    }
