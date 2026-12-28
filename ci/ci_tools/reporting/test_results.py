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


def junit_counts(files: list[Path]) -> tuple[int, int, int, int] | None:
    """Sum leaf JUnit suites, avoiding double counting aggregate suites.

    Implements summary-01.

    Counts are passed, failed, errors and skipped. Missing or malformed
    reports do not become zero tests or successful tests.
    """
    if not files:
        return None
    counts = [0, 0, 0, 0]
    for path in files:
        try:
            suites = list(ElementTree.parse(path).getroot().iter("testsuite"))
            leaves = [suite for suite in suites if not suite.findall("testsuite")]
            if not leaves:
                return None
            for suite in leaves:
                total = int(suite.attrib["tests"])
                failed, errors, skipped = (
                    int(suite.get(key, "0")) for key in ("failures", "errors", "skipped")
                )
                values = (total - failed - errors - skipped, failed, errors, skipped)
                if min(values) < 0:
                    return None
                counts = [a + b for a, b in zip(counts, values, strict=True)]
        except (OSError, ValueError, KeyError, ElementTree.ParseError):
            return None
    return tuple(counts)


def count_dict(counts: tuple[int, int, int, int] | None) -> dict | None:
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


def _ci_pytest_counts(path: Path) -> dict:
    """Split the CI pytest report only when its case outcomes match its totals.

    Older JUnit reports may omit case files or individual outcomes. Keep their
    valid aggregate as unclassified instead of guessing which suite ran.
    """
    total = junit_counts([path])
    fallback = {"ci-pytest-unclassified": count_dict(total)}
    if total is None:
        return fallback
    groups: dict[str, list[int]] = {}
    try:
        for suite in ElementTree.parse(path).getroot().iter("testsuite"):
            if suite.findall("testsuite"):
                continue
            for case in suite.findall("testcase"):
                outcomes = [
                    index
                    for index, tag in enumerate(("failure", "error", "skipped"), start=1)
                    if case.find(tag) is not None
                ]
                if len(outcomes) > 1:
                    return fallback
                counts = groups.setdefault(_case_suite(case), [0, 0, 0, 0])
                counts[outcomes[0] if outcomes else 0] += 1
    except (OSError, ElementTree.ParseError):
        return fallback
    if not groups or tuple(map(sum, zip(*groups.values(), strict=True))) != total:
        return fallback
    return {key: count_dict(tuple(counts)) for key, counts in groups.items()}


def read_test_results(root: Path) -> tuple[dict | None, dict]:
    """Read produced reports under the job's tests directory.

    Implements summary-01.
    Implements summary-06.

    Retain the existing aggregate and identify the reports actually produced.
    Unknown custom XML reports stay separate; missing reports are not zero.
    """
    files = sorted(root.rglob("*.xml"))
    total = count_dict(junit_counts(files))
    groups: dict[str, list[Path]] = {}
    suites = {}
    for path in files:
        relative = path.relative_to(root)
        if relative.as_posix() == "ci-unit.xml":
            suites.update(_ci_pytest_counts(path))
            continue
        if relative.parts[0] == "behave":
            key = "ci-behave"
        elif relative.as_posix() == "library-test.xml":
            key = "library-pytest"
        else:
            key = "other"
        groups.setdefault(key, []).append(path)
    suites.update({key: count_dict(junit_counts(paths)) for key, paths in groups.items()})
    return total, {key: suites[key] for key in SUITE_LABELS if key in suites}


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
