"""
---
kind: implementation
component: summary
purpose: Count native JUnit reports and distinguish CI unit, integration and other test suites.
context:
  architecture: ci/docs/architecture/execution.md
  requirements: ci/docs/design/summary.yml
---
"""

from pathlib import Path, PurePosixPath
from xml.etree import ElementTree

COUNT_FIELDS = ("passed", "failed", "errors", "skipped")
SUITE_LABELS = {
    "ci-unit": "CI unit",
    "ci-integration": "CI integration",
    "ci-pytest-unclassified": "CI pytest (unclassified)",
    "ci-behave": "CI Behave",
    "library-pytest": "Library pytest",
    "other": "Other native reports",
}


def valid_test_counts(value: object) -> bool:
    """Check that all four test counts are present and are nonnegative integers."""
    return (
        isinstance(value, dict)
        and set(value) == set(COUNT_FIELDS)
        and all(type(number) is int and number >= 0 for number in value.values())
    )


Counts = tuple[int, int, int, int]


def _sum_counts(counts: list[Counts | None]) -> Counts | None:
    """Combine available counts; one missing result makes the total unavailable."""
    if not counts or any(value is None for value in counts):
        return None
    return tuple(map(sum, zip(*counts, strict=True)))


def _read_suites(path: Path) -> list[tuple[ElementTree.Element, Counts]] | None:
    """Parse one report and validate the counts of each nonaggregate suite."""
    try:
        root = ElementTree.parse(path).getroot()
        leaves = [suite for suite in root.iter("testsuite") if not suite.findall("testsuite")]
        result = []
        for suite in leaves:
            total = int(suite.attrib["tests"])
            failed, errors, skipped = (
                int(suite.get(key, "0")) for key in ("failures", "errors", "skipped")
            )
            counts = (total - failed - errors - skipped, failed, errors, skipped)
            if min(counts) < 0:
                return None
            result.append((suite, counts))
        return result or None
    except (OSError, ValueError, LookupError, ElementTree.ParseError):
        return None


def _report_counts(suites: list[tuple[ElementTree.Element, Counts]] | None) -> Counts | None:
    """Return the total for an already parsed report."""
    return _sum_counts([counts for _, counts in suites]) if suites is not None else None


def junit_counts(files: list[Path]) -> Counts | None:
    """Sum leaf JUnit suites, avoiding double counting aggregate suites.

    Implements summary-01.

    Counts are passed, failed, errors and skipped. Missing or malformed
    reports do not become zero tests or successful tests.
    """
    return _sum_counts([_report_counts(_read_suites(path)) for path in files])


def count_dict(counts: Counts | None) -> dict | None:
    """Convert native count order to the saved report fields."""
    return dict(zip(COUNT_FIELDS, counts, strict=True)) if counts is not None else None


def _case_suite(case: ElementTree.Element) -> str:
    """Classify a CI pytest case using its recorded source file, not its name."""
    path = PurePosixPath(case.get("file", "").replace("\\", "/"))
    parts = path.parts
    if path.is_absolute() or ".." in parts:
        return "ci-pytest-unclassified"
    if parts[:1] == ("ci",):
        parts = parts[1:]
    if len(parts) > 2 and parts[:2] in (("tests", "unit"), ("tests", "integration")):
        return "ci-" + parts[1]
    return "ci-pytest-unclassified"


def _ci_pytest_counts(
    suites: list[tuple[ElementTree.Element, Counts]] | None, total: Counts | None
) -> dict:
    """Classify cases only when each leaf's outcomes agree with its own counts.

    Older JUnit reports may omit case files or individual outcomes. Keep their
    valid aggregate as unclassified instead of guessing which suite ran.
    """
    fallback = {"ci-pytest-unclassified": count_dict(total)}
    if suites is None:
        return fallback
    groups: dict[str, list[int]] = {}
    for suite, expected in suites:
        observed = [0, 0, 0, 0]
        for case in suite.findall("testcase"):
            outcomes = [
                index
                for index, tag in enumerate(("failure", "error", "skipped"), start=1)
                if case.find(tag) is not None
            ]
            if len(outcomes) > 1:
                return fallback
            outcome = outcomes[0] if outcomes else 0
            observed[outcome] += 1
            counts = groups.setdefault(_case_suite(case), [0, 0, 0, 0])
            counts[outcome] += 1
        if tuple(observed) != expected:
            return fallback
    return {key: count_dict(tuple(counts)) for key, counts in groups.items()} or fallback


def read_test_results(root: Path) -> tuple[dict | None, dict]:
    """Read produced reports under the job's tests directory.

    Implements summary-01.
    Implements summary-06.

    Read each file once so aggregate and per-suite counts use the same evidence.
    Unknown custom XML reports stay separate; missing reports are not zero.
    """
    totals = []
    groups: dict[str, list[Counts | None]] = {}
    suites = {}
    for path in sorted(root.rglob("*.xml")):
        parsed = _read_suites(path)
        total = _report_counts(parsed)
        totals.append(total)
        relative = path.relative_to(root)
        if relative.as_posix() == "ci-unit.xml":
            suites.update(_ci_pytest_counts(parsed, total))
            continue
        if relative.parts[0] == "behave":
            key = "ci-behave"
        elif relative.as_posix() == "library-test.xml":
            key = "library-pytest"
        else:
            key = "other"
        groups.setdefault(key, []).append(total)
    suites.update({key: count_dict(_sum_counts(counts)) for key, counts in groups.items()})
    return count_dict(_sum_counts(totals)), {
        key: suites[key] for key in SUITE_LABELS if key in suites
    }


def valid_test_suites(value: object, total: object) -> bool:
    """Check optional saved suite counts and their agreement with the aggregate.

    An unavailable report makes the aggregate unavailable, while other valid
    suites may still be reported. Old reports without this field remain valid.
    """
    if not isinstance(value, dict) or not set(value) <= set(SUITE_LABELS):
        return False
    if any(counts is not None and not valid_test_counts(counts) for counts in value.values()):
        return False
    if not value or any(counts is None for counts in value.values()):
        return total is None
    return valid_test_counts(total) and all(
        sum(counts[field] for counts in value.values()) == total[field] for field in COUNT_FIELDS
    )
