"""Check native focused selection without executing unrelated tests."""

import json
from pathlib import Path

import pytest

from ci.ci_tools.adapters.project import focused_command
from ci.ci_tools.cli import build_main
from ci.ci_tools.model import Task

ROOT = Path(__file__).resolve().parents[3]


@pytest.mark.parametrize("selector,task,original", [
    ("ci/tests/execution/test_executor.py::test_source_tests_do_not_require_packaging",
     Task.CI_UNIT, "ci/tests"),
    ("ci/tests/planning", Task.CI_UNIT, "ci/tests"),
    ("ci/features/build.feature:3", Task.CI_BDD, "ci/features"),
])
def test_native_selector(selector, task, original, tmp_path):
    """project-02: Keep one native selector as a single positional argument."""
    actual, argv = focused_command(ROOT, tmp_path, selector)
    assert actual == task
    assert selector in argv
    assert original not in argv


@pytest.mark.parametrize("selector", [
    "--help", "../tests", "ci/tests/../../tests", "ci/tests/no-such-file.py",
    "ci/features/build.feature:0", "ci/features/build.feature:bad",
    "ci/tests/execution/test_executor.py::",
])
def test_invalid_selector(selector, tmp_path):
    """project-02: Refuse paths outside the test trees and malformed locations."""
    with pytest.raises(ValueError):
        focused_command(ROOT, tmp_path, selector)


def test_one_native_pytest_case(tmp_path, monkeypatch):
    """cli-02: A recorded run executes one test and not its failing neighbor."""
    import subprocess

    root = tmp_path / "checkout"
    folder = root / "ci/tests"
    folder.mkdir(parents=True)
    (root / "ci/pyproject.toml").write_text("[tool.pytest.ini_options]\n", encoding="utf-8")
    (root / "build.yml").write_text((ROOT / "build.yml").read_text(), encoding="utf-8")
    (folder / "test_sample.py").write_text(
        "def test_selected():\n    assert True\n\ndef test_other():\n    assert False\n",
        encoding="utf-8")
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    subprocess.run(["git", "-C", str(root), "add", "."], check=True)
    subprocess.run(["git", "-C", str(root), "-c", "user.name=Test",
                    "-c", "user.email=test@example.invalid", "commit", "-qm", "fixture"], check=True)
    for name in ("GITHUB_ACTIONS", "GITHUB_EVENT_NAME"):
        monkeypatch.delenv(name, raising=False)
    output = tmp_path / "run"
    selector = "ci/tests/test_sample.py::test_selected"
    assert build_main(["--root", str(root), "--output", str(output),
                       "--target", "ci-test", "--test", selector]) == 0
    evidence = json.loads((output / "run.json").read_text())
    assert evidence["plan"]["tasks"] == ["ci-unit"]
    assert evidence["metadata"]["test_selection"] == selector
    assert evidence["wheels"] == {}
    from xml.etree import ElementTree
    cases = ElementTree.parse(output / "tests/ci-unit.xml").getroot().findall(".//testcase")
    assert [case.get("name") for case in cases] == ["test_selected"]


def test_focused_selection_cannot_replace_full_check():
    """cli-02: Explicit test selection is unavailable on the full build target."""
    with pytest.raises(SystemExit) as exc:
        build_main(["--target", "dev", "--test", "ci/tests"])
    assert exc.value.code == 2
