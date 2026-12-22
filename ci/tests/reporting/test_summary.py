"""Render actual evidence fixtures without invoking GitHub or build tools.

---
kind: tests
component: summary
purpose: "Render actual evidence fixtures without invoking GitHub or build tools."
context:
  architecture: ci/docs/architecture/execution.md
  requirements: ci/docs/requirements/summary.yml
---
"""

import json

import pytest

from ci.ci_tools.reporting.summary import junit_counts, report


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


def test_junit_leaf_counts_and_errors(tmp_path):
    xml = tmp_path / "test.xml"
    xml.write_text('<testsuites tests="5"><testsuite tests="5">'
                   '<testsuite tests="5" failures="1" errors="1" skipped="1"/>'
                   '</testsuite></testsuites>')
    assert junit_counts([xml]) == (2, 1, 1, 1)
    assert junit_counts([]) is None
    xml.write_text("<broken")
    assert junit_counts([xml]) is None


def test_build_summary_preserves_status_and_counts(tmp_path):
    output = tmp_path / "output"
    run = output / "run"
    write_json(run / "run.json", {
        "metadata": {"revision": "abc", "workers": "2", "selection_reason": "test"},
        "request": {"scope": "all"}, "plan": {"tasks": ["ci-unit", "ci-bdd", "library-test"]},
        "passed": False, "timing_s": {"execution": 1.2},
        "results": [{"task": "ci-unit", "status": "failed", "duration_s": 0.3},
                    {"task": "ci-bdd", "status": "passed", "duration_s": 0.2},
                    {"task": "library-test", "status": "blocked", "duration_s": 0.0,
                     "reason": "Blocked | by CI"}],
    })
    (run / "ci-unit.xml").write_text('<testsuite tests="4" failures="1"/>')
    summary = tmp_path / "github.md"
    result = report(output, "build", job_status="failure", github_summary=summary)
    assert "Build failed" in result
    assert "| CI unit tests | 3 | 1 | 0 | 0 | failed |" in result
    assert "report unavailable" in result
    assert "| Library tests | — | — | — | — | blocked |" in result
    assert "Blocked &#124; by CI" in result
    assert "not selected" in result
    assert summary.read_text() == (output / "reports/summary.md").read_text() == result
    suites = json.loads((output / "reports/test-counts.json").read_text())["suites"]
    assert suites[0]["counts"] == {"passed": 3, "failed": 1, "errors": 0, "skipped": 0}
    assert suites[1]["counts"] is None
    assert suites[2]["evidence"] == "blocked"


def test_missing_evidence_and_empty_plan_are_distinct(tmp_path):
    output = tmp_path / "out"
    assert "evidence unavailable" in report(output, "build", job_status="failure")
    write_json(output / "run/run.json", {"metadata": {}, "request": {"scope": "changed"},
               "plan": {"tasks": []}, "passed": True, "timing_s": {}, "results": []})
    result = report(output, "build")
    assert "No build tasks selected" in result
    assert "Selected tasks passed" not in result


@pytest.mark.parametrize("action,result,expected", [
    ("build", {"state": "requested", "branch": "dev"}, "not yet verified"),
    ("merge", {"method": "squash", "verification": {"state": "requested"}}, "requested separately"),
    ("cleanup", {"branches": [{"name": "feature/a", "status": "deleted", "reason": "merged"}]}, "deleted"),
    ("release", {"status": "prepared", "tag": "v0.1.0", "wheels": {}}, "v0.1.0"),
    ("timing", {"jobs": [{"name": "Build", "duration_s": 3.0}]}, "3.000 s"),
])
def test_command_reports(tmp_path, action, result, expected):
    write_json(tmp_path / "command/command.json", {"status": "success",
               "request": {"action": action, "args": []}, "result": result})
    assert expected in report(tmp_path, "command")


def test_failed_command_is_not_success(tmp_path):
    write_json(tmp_path / "command/command.json", {"status": "failed",
               "error": "<invalid>|request"})
    result = report(tmp_path, "command")
    assert "Command failed" in result
    assert "&lt;invalid&gt;&#124;request" in result
