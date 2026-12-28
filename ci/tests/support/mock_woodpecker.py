"""
---
kind: test_support
component: mock-woodpecker
purpose: Write controlled workflow markers and output files instead of running Woodpecker.
subject: ci/tests
context:
  architecture: ci/docs/architecture/execution.md
---
"""

from pathlib import Path
from zipfile import ZipFile


class MockWoodpecker:
    """Simulate only native workflow execution inside the expected checkout."""

    def __init__(self, checkout):
        self.checkout = checkout
        self.native_calls = []
        self.native_exit = 0
        self.pytest_report: str | None = None

    def run_native(self, root, args, log, *, label):
        """Produce native workflow result files without installing or running Woodpecker."""
        assert root == self.checkout
        assert args[:2] == ["woodpecker-cli", "exec"]
        assert label == "woodpecker"
        self.native_calls.append(args)
        output = Path(
            next(arg.removeprefix("JOB_OUTPUT=") for arg in args if arg.startswith("JOB_OUTPUT="))
        )
        definition = Path(args[-1])
        files = sorted(definition.glob("*.yml")) if definition.is_dir() else [definition]
        markers = output / "reports/workflows"
        markers.mkdir(parents=True)
        for path in files:
            marker = f"started\nexit={self.native_exit}\n"
            if path.stem == "ci-pytest":
                report = output / "tests/ci-unit.xml"
                report.parent.mkdir()
                failed = int(self.native_exit != 0)
                case = '<failure message="simulated failure"/>' if failed else ""
                default = (
                    f'<testsuite tests="1" failures="{failed}" errors="0" skipped="0">'
                    f'<testcase name="example" file="tests/unit/test_example.py">{case}</testcase>'
                    "</testsuite>"
                )
                # Tests may supply mixed or malformed native XML to exercise the real reader.
                report.write_text(
                    default if self.pytest_report is None else self.pytest_report,
                    encoding="utf-8",
                )
                marker = f"started\ntests/ci-unit.xml\nexit={self.native_exit}\n"
            elif path.stem == "packages":
                for group in ("ci", "library"):
                    wheel = output / "products" / group / "fixture-0.1.0-py3-none-any.whl"
                    wheel.parent.mkdir(parents=True)
                    with ZipFile(wheel, "w") as archive:
                        archive.writestr(
                            "fixture-0.1.0.dist-info/METADATA",
                            "Name: fixture\nVersion: 0.1.0\n",
                        )
                marker = f"started\nproducts\nexit={self.native_exit}\n"
            (markers / f"{path.stem}.txt").write_text(marker)
        log.write_text("Simulated native workflow output\n")
        return self.native_exit
