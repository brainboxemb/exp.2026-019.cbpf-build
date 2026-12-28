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

from ci.ci_tools.reporting.test_results import read_test_results

ROOT = Path(__file__).resolve().parents[4]
PYTEST = [sys.executable, "-m", "pytest", "-c", "ci/pyproject.toml"]


def test_source_entry_point_without_installed_package(monkeypatch):
    """uc01-01, sys01-02: Execute a real CI command from source with site packages disabled."""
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
    """uc01-02, sys02-01, sys02-05, summary-06: Execute only the chosen unit cases from source."""
    report = tmp_path / "ci-unit.xml"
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
    total, suites = read_test_results(tmp_path)
    assert total == {"passed": len(cases), "failed": 0, "errors": 0, "skipped": 0}
    assert suites == {"ci-unit": total}


def test_source_integration_selection_uses_local_git(tmp_path, monkeypatch):
    """uc01-02, sys02-04, sys02-06, summary-06: Select a real Git integration case without network access."""
    monkeypatch.setenv("GIT_ALLOW_PROTOCOL", "file")
    report = tmp_path / "ci-unit.xml"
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
    total, suites = read_test_results(tmp_path)
    assert total == {"passed": 1, "failed": 0, "errors": 0, "skipped": 0}
    assert suites == {"ci-integration": total}


def collect(selection):
    """Collect actual pytest node IDs relative to the CI product root."""
    result = subprocess.run(
        [*PYTEST, selection, "--collect-only", "-q"],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    nodeids = [
        line.removeprefix("ci/")
        for line in result.stdout.splitlines()
        if line.startswith(("tests/", "ci/tests/")) and "::" in line
    ]
    assert nodeids and len(set(nodeids)) == len(nodeids)
    return set(nodeids)


def test_ci_pytest_collection_excludes_consumer():
    """uc01-02, sys02-01, sys02-04, sys02-07: Partition CI tests into independent selectable suites.

    Scenario:
    - Collect the full CI pytest suite, unit directory and integration directory
      through their documented source commands.
    - Require the two layers to be disjoint and together equal to the full suite.
    - Check that every collected file belongs to its own test layer. Consumer
      tests and test support modules must not appear in the collection.
    """
    all_cases = collect("ci/tests")
    unit = collect("ci/tests/unit")
    integration = collect("ci/tests/integration")
    assert not unit & integration
    assert unit | integration == all_cases
    for layer, cases in (("unit", unit), ("integration", integration)):
        assert all(node.startswith(f"tests/{layer}/") for node in cases)
        actual_files = {node.split("::", 1)[0] for node in cases}
        expected_files = {
            path.relative_to(ROOT / "ci").as_posix()
            for path in (ROOT / "ci/tests" / layer).rglob("test_*.py")
        }
        assert actual_files == expected_files
