"""
---
kind: tests
component: workflow-evidence
purpose: Read workflow marker files and reject overlapping output claims.
tests: [ci/ci_tools/storage/workflow_evidence.py]
context:
  architecture: ci/docs/architecture/job.md
---
"""

# Use real temporary marker files, without launching a workflow. Check which
# workflow started and which output paths it claims, including unfinished work.

import pytest


def test_workflow_evidence_distinguishes_unfinished_and_unexecuted(tmp_path):
    """job-05: Do not invent a result for a workflow that did not finish."""
    from ci.ci_tools.storage.workflow_evidence import read_workflow_results

    reports = tmp_path / "reports/workflows"
    reports.mkdir(parents=True)
    (reports / "selected.txt").write_text("started\ntests/unit.xml\n")
    assert read_workflow_results(tmp_path, ["selected", "other"]) == {
        "selected": {"exit_code": None, "paths": ["tests/unit.xml"]}
    }
    (reports / "other.txt").write_text("started\ntests\nexit=0\n")
    with pytest.raises(ValueError, match="Overlapping"):
        read_workflow_results(tmp_path, ["selected", "other"])
