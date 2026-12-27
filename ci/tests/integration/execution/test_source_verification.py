"""
---
kind: tests
component: source-verification
purpose: Verify that the source checkout supports the documented local test entry points.
context:
  architecture: ci/docs/architecture/execution.md
  verification: ci/docs/operations.md#test-a-change
---
"""

# Run the real source entry point and selected pytest commands in child processes.
# Check their JUnit results and confirm CI tests are separate from consumer tests.
# One selected integration test uses a local Git remote; no wheel is built.

import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[4]
PYTEST = [sys.executable, "-m", "pytest", "-c", "ci/pyproject.toml"]


def test_source_entry_point_without_installed_package(monkeypatch):
    """sys01-02: Execute a real CI command from source with site packages disabled."""
    monkeypatch.setenv("SOURCE", "dev")
    monkeypatch.setenv("TARGET", "main")
    monkeypatch.setenv("SAME_REPO", "true")
    result = subprocess.run(
        [sys.executable, "-E", "-S", "-m", "ci", "check-route"],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    assert result.stdout.strip() == "merge"


@pytest.mark.parametrize(
    "selection,count",
    [
        ("ci/tests/unit/repository/merge", None),
        ("ci/tests/unit/repository/merge/test_merge_routes.py", 1),
        ("ci/tests/unit/repository/merge/test_merge_routes.py::test_merge_routes", 1),
        (
            "ci/tests/unit/commands/test_request.py::test_optional_reason_does_not_change_selection[dev]",
            1,
        ),
    ],
)
def test_source_pytest_selection(tmp_path, selection, count):
    """sys02-01, sys02-05: Execute only the chosen source test cases without a package build."""
    report = tmp_path / "selected.xml"
    subprocess.run(
        [*PYTEST, selection, "-q", f"--junitxml={report}"],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    cases = ET.parse(report).findall(".//testcase")
    selected = ROOT / selection.split("::", 1)[0]
    actual_files = {case.attrib["file"] for case in cases}
    if count is None:
        # A directory can grow as new tests are added. Check its complete file set.
        expected_files = {
            path.relative_to(ROOT / "ci").as_posix() for path in selected.rglob("test_*.py")
        }
        assert expected_files
        assert actual_files == expected_files
    else:
        assert len(cases) == count
        assert actual_files == {selected.relative_to(ROOT / "ci").as_posix()}
    assert all(case.find("failure") is None and case.find("error") is None for case in cases)
    assert all(case.find("skipped") is None for case in cases)
    if "::" in selection:
        assert cases[0].attrib["name"] == selection.split("::")[-1]


def test_source_integration_selection_uses_local_git(tmp_path, monkeypatch):
    """sys02-04, sys02-06: Run one real Git integration case using only local file transport."""
    monkeypatch.setenv("GIT_ALLOW_PROTOCOL", "file")
    report = tmp_path / "integration.xml"
    subprocess.run(
        [
            *PYTEST,
            "ci/tests/integration/storage/test_snapshot.py::test_failed_mutation_does_not_change_ref",
            "-q",
            f"--junitxml={report}",
        ],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    cases = ET.parse(report).findall(".//testcase")
    assert len(cases) == 1
    assert cases[0].attrib["name"] == "test_failed_mutation_does_not_change_ref"
    assert not list(cases[0].iter("failure")) and not list(cases[0].iter("error"))
    assert cases[0].find("skipped") is None


def test_ci_pytest_collection_excludes_consumer():
    """sys02-07: The full CI source test command collects CI tests, not consumer tests."""
    result = subprocess.run(
        [*PYTEST, "ci/tests", "--collect-only", "-q"],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    nodeids = [line for line in result.stdout.splitlines() if "::test_" in line]
    assert nodeids
    # pytest reports paths relative to its CI rootdir, not the checkout root.
    assert all(line.startswith(("tests/", "ci/tests/")) for line in nodeids)
    assert any("test_merge_routes.py::test_merge_routes" in line for line in nodeids)
    assert not any("test_library.py::" in line for line in nodeids)
