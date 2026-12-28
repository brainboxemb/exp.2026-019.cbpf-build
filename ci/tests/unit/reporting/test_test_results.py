"""
---
kind: tests
component: summary
purpose: Count native test results by suite and preserve unavailable or unclassified results.
tests: [ci/ci_tools/reporting/test_results.py, ci/ci_tools/reporting/summary.py, ci/ci_tools/storage/run_record.py]
context:
  architecture: ci/docs/architecture/execution.md
  requirements: ci/docs/design/summary.yml
---
"""

import pytest

from ci.ci_tools.reporting.summary import JobReport
from ci.ci_tools.reporting.test_results import count_dict, read_test_results, valid_test_suites
from ci.ci_tools.storage.run_record import compact_job


def write_report(root, name, source):
    """Write one native XML report at its output-relative path."""
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(source)


def counts(passed=0, failed=0, errors=0, skipped=0):
    """Create the expected saved count fields."""
    return dict(passed=passed, failed=failed, errors=errors, skipped=skipped)


def test_native_suite_breakdown(tmp_path):
    """summary-06, sys05-21: Distinguish all actual native test report groups.

    Scenario:
    - Supply nested pytest suites with unit, integration and unknown source paths,
      plus native Behave, library and custom reports.
    - Read the aggregate and independent counts; include failed, error and skipped
      cases once and keep cases without a recognized source path unclassified.
    """
    write_report(
        tmp_path,
        "ci-unit.xml",
        '<testsuites><testsuite tests="6"><testsuite tests="6" failures="1" errors="1" skipped="1">'
        '<testcase file="tests/unit/test_one.py"/>'
        '<testcase file="ci/tests/unit/test_one.py"><failure/></testcase>'
        '<testcase file="tests/integration/test_two.py"><error/></testcase>'
        '<testcase file="ci/tests/integration/test_two.py"><skipped/></testcase>'
        '<testcase file="tests\\integration\\test_two.py"/>'
        '<testcase classname="tests.unit.fake"/>'
        "</testsuite></testsuite></testsuites>",
    )
    write_report(tmp_path, "behave/one.xml", '<testsuite tests="2" failures="1"/>')
    write_report(tmp_path, "behave/two.xml", '<testsuite tests="1"/>')
    write_report(tmp_path, "library-test.xml", '<testsuite tests="4" skipped="1"/>')
    write_report(tmp_path, "custom/one.xml", '<testsuite tests="1"/>')
    total, suites = read_test_results(tmp_path)
    assert total == counts(9, 2, 1, 2)
    assert suites == {
        "ci-unit": counts(1, 1),
        "ci-integration": counts(1, errors=1, skipped=1),
        "ci-pytest-unclassified": counts(1),
        "ci-behave": counts(2, 1),
        "library-pytest": counts(3, skipped=1),
        "other": counts(1),
    }
    assert valid_test_suites(suites, total)


@pytest.mark.parametrize("layer", ["unit", "integration"])
def test_selected_layer_has_no_invented_zero_rows(tmp_path, layer):
    """summary-06: Report only the executed layer in a single-suite selection."""
    write_report(
        tmp_path,
        "ci-unit.xml",
        f'<testsuite tests="1"><testcase file="tests/{layer}/test_one.py"/></testsuite>',
    )
    total, suites = read_test_results(tmp_path)
    assert total == counts(1)
    assert suites == {f"ci-{layer}": counts(1)}
    assert valid_test_suites(suites, total)


@pytest.mark.parametrize(
    "xml",
    [
        '<testsuite tests="2"/>',
        '<testsuite tests="2"><testcase file="tests/unit/test_one.py"/></testsuite>',
        '<testsuite tests="2"><testcase file="tests/unit/test_one.py"><failure/>'
        "<error/></testcase></testsuite>",
        '<testsuite tests="2"><testcase file="tests/unit/test_one.py"><failure/></testcase>'
        '<testcase file="tests/integration/test_two.py"/></testsuite>',
    ],
)
def test_incomplete_case_evidence_remains_unclassified(tmp_path, xml):
    """summary-06: Retain the native aggregate without claiming unsupported layer counts."""
    write_report(tmp_path, "ci-unit.xml", xml)
    total, suites = read_test_results(tmp_path)
    assert total == counts(2)
    assert suites == {"ci-pytest-unclassified": counts(2)}
    assert valid_test_suites(suites, total)


def test_leaf_case_outcomes_must_match_their_own_suite(tmp_path):
    """summary-06: Contradictory leaf outcomes cannot establish per-layer counts.

    Each native suite declares its own counts. Swapping the failed case between
    suites leaves the overall totals unchanged, but is not valid layer evidence.
    Keep the available aggregate and mark the breakdown unclassified.
    """
    write_report(
        tmp_path,
        "ci-unit.xml",
        '<testsuites><testsuite tests="1" failures="1">'
        '<testcase file="tests/unit/test_one.py"/>'
        '</testsuite><testsuite tests="1">'
        '<testcase file="tests/integration/test_two.py"><failure/></testcase>'
        "</testsuite></testsuites>",
    )
    total, suites = read_test_results(tmp_path)
    assert total == counts(1, 1)
    assert suites == {"ci-pytest-unclassified": total}


def test_consistent_leaf_suites_are_classified_independently(tmp_path):
    """summary-06: Combine valid case counts across multiple native leaf suites."""
    write_report(
        tmp_path,
        "ci-unit.xml",
        '<testsuites><testsuite tests="1" failures="1">'
        '<testcase file="tests/unit/test_one.py"><failure/></testcase>'
        '</testsuite><testsuite tests="1">'
        '<testcase file="tests/integration/test_two.py"/>'
        "</testsuite></testsuites>",
    )
    total, suites = read_test_results(tmp_path)
    assert total == counts(1, 1)
    assert suites == {"ci-unit": counts(failed=1), "ci-integration": counts(1)}
    assert valid_test_suites(suites, total)


def test_unknown_xml_encoding_does_not_hide_other_results(tmp_path):
    """summary-01, summary-06: An unreadable encoding is unavailable, not a job exception."""
    write_report(
        tmp_path,
        "ci-unit.xml",
        '<?xml version="1.0" encoding="unknown-encoding"?><testsuite tests="1"/>',
    )
    write_report(tmp_path, "behave/one.xml", '<testsuite tests="1"/>')
    total, suites = read_test_results(tmp_path)
    assert total is None
    assert suites == {"ci-pytest-unclassified": None, "ci-behave": counts(1)}


def test_unrecognized_case_paths_are_not_layer_evidence(tmp_path):
    """summary-06: Do not infer the layer from a name, absolute or parent-relative file."""
    write_report(
        tmp_path,
        "ci-unit.xml",
        '<testsuite tests="3"><testcase classname="tests.unit.test_one"/>'
        '<testcase file="/tests/integration/test_one.py"/>'
        '<testcase file="tests/unit/../integration/test_one.py"/></testsuite>',
    )
    total, suites = read_test_results(tmp_path)
    assert total == counts(3)
    assert suites == {"ci-pytest-unclassified": counts(3)}


def test_missing_and_invalid_reports_are_unavailable(tmp_path):
    """summary-06, sys05-04: Keep available counts when another report is unreadable."""
    assert read_test_results(tmp_path) == (None, {})
    write_report(tmp_path, "ci-unit.xml", "<broken")
    write_report(tmp_path, "behave/one.xml", '<testsuite tests="2"/>')
    total, suites = read_test_results(tmp_path)
    assert total is None
    assert suites == {"ci-pytest-unclassified": None, "ci-behave": counts(2)}
    assert valid_test_suites(suites, total)
    rendered = "\n".join(JobReport({"test_suites": suites, "test_counts": total}).render())
    assert "| CI pytest (unclassified) | — | — | — | — |" in rendered
    assert "| CI Behave | 2 | 0 | 0 | 0 |" in rendered


def job_evidence(**changes):
    """Return a successful native job record for saved-count validation."""
    return {
        "engine": "woodpecker",
        "schema_version": 1,
        "workflows": ["ci-pytest"],
        "exit_code": 0,
        "passed": True,
        "test_counts": counts(3),
        **changes,
    }


def test_saved_suite_counts_are_retained_and_rendered():
    """summary-06: Preserve a verified breakdown and accept older aggregate-only jobs."""
    suites = {"ci-unit": counts(2), "ci-integration": counts(1)}
    evidence = job_evidence(test_suites=suites)
    assert compact_job(evidence)["test_suites"] == suites
    rendered = "\n".join(JobReport(evidence).render())
    assert "| CI unit | 2 | 0 | 0 | 0 |" in rendered
    assert "| CI integration | 1 | 0 | 0 | 0 |" in rendered
    assert "| CI Behave |" not in rendered
    assert "test_suites" not in compact_job(job_evidence())
    assert "Tests by suite" not in "\n".join(JobReport(job_evidence()).render())


@pytest.mark.parametrize(
    "suites",
    [
        [],
        {},
        {"made-up": counts(3)},
        {"ci-unit": counts(2)},
        {"ci-unit": counts(-1), "ci-integration": counts(4)},
        {"ci-unit": counts(True), "ci-integration": counts(2)},
        {"ci-unit": None},
        {"ci-unit": {"passed": 3}},
    ],
)
def test_invalid_saved_suite_counts_are_not_verified(suites):
    """summary-06, sys05-04: Refuse malformed or contradictory retained count data."""
    evidence = job_evidence(test_suites=suites)
    assert not valid_test_suites(suites, evidence["test_counts"])
    with pytest.raises(ValueError, match="Invalid job test-suite counts"):
        compact_job(evidence)
    assert "Tests by suite" not in "\n".join(JobReport(evidence).render())


def test_count_dict_preserves_zero_counts():
    """summary-01: Distinguish an actual empty native report from no report."""
    assert count_dict((0, 0, 0, 0)) == counts()
    assert count_dict(None) is None
