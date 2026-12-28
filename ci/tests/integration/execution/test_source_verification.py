"""
---
kind: tests
component: source-verification
purpose: Verify that the source checkout supports the documented local test entry points.
tests:
  - ci/ci_tools/cli.py
  - ci/ci_tools/reporting/test_results.py
  - ci/ci_tools/documentation/context.py
context:
  architecture: ci/docs/architecture/execution.md
  verification: ci/docs/operations.md#test-a-change
---
"""

# Run the real source entry point and selected pytest commands in child processes.
# Check their JUnit results and confirm CI tests are separate from consumer tests.
# One selected integration test uses a local Git remote; no wheel is built.

import json
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
import yaml

from ci.ci_tools.documentation.context import ContextIndex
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
    if "test_optional_reason_does_not_change_selection" in selection:
        assert cases[0].findall("properties/property[@name='verifies']")[0].get("value") == (
            "commands-08, sys04-06"
        )
    if "test_merge_routes.py" in selection:
        assert not cases[0].findall("properties/property[@name='verifies']")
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


def collect(selection, destination):
    """Read real pytest collection IDs and the requirement properties attached by the hook."""
    result = subprocess.run(
        [
            *PYTEST,
            "-p",
            "ci.tests.support.collection_report",
            "--ci-collection-report",
            str(destination),
            selection,
            "--collect-only",
            "-q",
        ],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    records = json.loads(destination.read_text())
    cases = {item["nodeid"].removeprefix("ci/"): item["verifies"] for item in records}
    assert cases and len(cases) == len(records)
    return cases


def source_cases(nodeids):
    """Map parameterized native node IDs to the authored qualified test names."""
    return {
        node: (
            "ci/" + node.partition("::")[0],
            node.partition("::")[2].partition("[")[0].replace("::", "."),
        )
        for node in nodeids
    }


def test_ci_pytest_collection_excludes_consumer(tmp_path):
    """uc01-02, sys02-01, sys02-04, sys02-07, context-07, sys07-07: Partition CI tests and check authored links.

    Scenario:
    - Collect the full CI pytest suite, unit directory and integration directory
      through their documented source commands.
    - Require the two layers to be disjoint and together equal to the full suite.
    - Compare each collected function and its actual requirement properties to
      the source index, including parameterized instances. No consumer tests
      or test support modules may appear.
    """
    all_cases = collect("ci/tests", tmp_path / "all.json")
    unit = collect("ci/tests/unit", tmp_path / "unit.json")
    integration = collect("ci/tests/integration", tmp_path / "integration.json")
    assert not unit.keys() & integration.keys()
    assert unit | integration == all_cases
    for layer, cases in (("unit", unit), ("integration", integration)):
        assert all(node.startswith(f"tests/{layer}/") for node in cases)
        actual_files = {node.split("::", 1)[0] for node in cases}
        expected_files = {
            path.relative_to(ROOT / "ci").as_posix()
            for path in (ROOT / "ci/tests" / layer).rglob("test_*.py")
        }
        assert actual_files == expected_files

    index = ContextIndex(ROOT)
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    state = (
        "dirty"
        if subprocess.check_output(["git", "status", "--porcelain"], cwd=ROOT).strip()
        else "clean"
    )
    output = tmp_path / "context"
    index.write(output, revision, state)
    groups = yaml.safe_load((output / "tests.yml").read_text())["products"]["ci-tools"]
    declared = {
        (entry["source"], case["name"]): case["verifies"]
        for entries in groups.values()
        for entry in entries
        if entry["source"].startswith("ci/tests/")
        for case in entry.get("cases", [])
    }
    collected = source_cases(all_cases)
    assert set(collected.values()) == set(declared)
    for node, source in collected.items():
        expected = [", ".join(declared[source])] if declared[source] else []
        assert all_cases[node] == expected, node


def test_native_requirement_properties_include_unsuccessful_cases(tmp_path):
    """context-07, sys07-07: Preserve authored requirement IDs on actual pytest results.

    Scenario:
    - Run a temporary test module through native pytest with the CI test plugin.
    - Execute a parameterized linked test with one failure, a linked skipped case,
      a linked setup error, and an unlinked passing case.
    - Check the native JUnit property and outcome of each case independently.
      Repeated IDs are deduplicated and ordinary prose cannot create a link.
    """
    source = tmp_path / "test_outcomes.py"
    source.write_text(
        '''import pytest

@pytest.mark.parametrize("value", [0, 1])
def test_linked(value):
    """sys05-04, summary-01, sys05-04: Example linked case."""
    assert value == 0

@pytest.mark.skip(reason="unavailable")
def test_skipped():
    """sys05-04: Example skipped case."""

@pytest.fixture
def broken():
    raise RuntimeError("setup failed")

def test_setup_error(broken):
    """sys05-04: Example setup error."""

def test_unlinked():
    """Check result: sys05-04 is mentioned but not declared."""
    assert True
'''
    )
    report = tmp_path / "outcomes.xml"
    result = subprocess.run(
        [
            *PYTEST,
            "-p",
            "ci.tests.conftest",
            f"--confcutdir={tmp_path}",
            f"--rootdir={tmp_path}",
            str(source),
            "-q",
            f"--junitxml={report}",
        ],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 1, result.stdout + result.stderr
    cases = {case.attrib["name"]: case for case in ET.parse(report).findall(".//testcase")}
    assert set(cases) == {
        "test_linked[0]",
        "test_linked[1]",
        "test_skipped",
        "test_setup_error",
        "test_unlinked",
    }
    for name in ("test_linked[0]", "test_linked[1]", "test_skipped", "test_setup_error"):
        expected = "summary-01, sys05-04" if name.startswith("test_linked") else "sys05-04"
        props = cases[name].findall("properties/property[@name='verifies']")
        assert [prop.get("value") for prop in props] == [expected]
    assert not cases["test_unlinked"].findall("properties/property[@name='verifies']")
    assert cases["test_linked[0]"].find("failure") is None
    assert cases["test_linked[1]"].find("failure") is not None
    assert cases["test_skipped"].find("skipped") is not None
    assert cases["test_setup_error"].find("error") is not None
