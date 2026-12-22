"""Render recorded build and command evidence as Markdown for GitHub Actions.

---
kind: implementation
component: summary
purpose: "Render recorded build and command evidence as Markdown for GitHub Actions."
context:
  architecture: ci/docs/architecture/execution.md
  requirements: ci/docs/requirements/summary.yml
---
"""

import argparse
import html
import json
import os
from pathlib import Path
from xml.etree import ElementTree

from ..model import Task
from .layout import evidence_root
from .manifest import write_manifest


def cell(value: object) -> str:
    """Render external data as plain text in a Markdown table."""
    if value is None:
        return "—"
    text = html.escape(str(value)).replace("|", "&#124;")
    for char in ("\\", "`", "*", "_", "[", "]"):
        text = text.replace(char, f"&#{ord(char)};")
    return text.replace("\r", " ").replace("\n", " ")


def table(headers: tuple[str, ...], rows) -> str:
    """Create one Markdown table with escaped data cells."""
    return "\n".join(["| " + " | ".join(headers) + " |",
                      "| " + " | ".join("---" for _ in headers) + " |",
                      *("| " + " | ".join(map(cell, row)) + " |" for row in rows)])


def duration(value: float | None) -> str:
    """Report observed seconds without inventing missing intervals."""
    return "—" if value is None else f"{value:.3f} s"


def junit_counts(files: list[Path]) -> tuple[int, int, int, int] | None:
    """Sum leaf JUnit suites, avoiding double counting aggregate suites.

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
                failed, errors, skipped = (int(suite.get(key, "0"))
                                            for key in ("failures", "errors", "skipped"))
                values = (total - failed - errors - skipped, failed, errors, skipped)
                if min(values) < 0:
                    return None
                counts = [a + b for a, b in zip(counts, values)]
        except (OSError, ValueError, KeyError, ElementTree.ParseError):
            return None
    return tuple(counts)


def read_json(path: Path) -> dict | None:
    """Read an existing evidence object, or mark unavailable evidence."""
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else None
    except (OSError, ValueError):
        return None


def test_evidence(root: Path, report: dict) -> list[dict]:
    """Summarize test evidence without persisting individual test names or logs."""
    tests = root / "tests" if (root / "tests").is_dir() else root
    bdd = tests / "behave" if tests != root else root / "bdd"
    selected = report["plan"]["tasks"]
    results = {r["task"]: r for r in report["results"]}
    suites = (("CI unit tests", Task.CI_UNIT, [tests / "ci-unit.xml"]),
              ("Behave scenarios", Task.CI_BDD, sorted(bdd.glob("*.xml"))),
              ("Library tests", Task.LIBRARY_TEST, [tests / "library-test.xml"]))
    records = []
    for name, task, files in suites:
        status = results.get(task.value, {}).get("status")
        counts = None
        if task.value not in selected or status == "blocked":
            evidence = status or "not selected"
        else:
            counts = junit_counts(files)
            evidence = (status or "missing result") if counts is not None else "report unavailable"
        records.append({"suite": name, "task": task.value, "evidence": evidence,
                        "counts": dict(zip(("passed", "failed", "errors", "skipped"), counts))
                        if counts is not None else None})
    return records


def build_summary(output: Path, records: list[dict] | None = None) -> list[str]:
    """Describe the selected tasks, observed results and test evidence."""
    root = evidence_root(output, "build")
    report = read_json(root / "run.json")
    if report is None:
        return ["## ⚠️ Build evidence unavailable",
                "No readable run.json was recorded. See the preceding workflow steps."]
    metadata = report["metadata"]
    results = {r["task"]: r for r in report["results"]}
    selected = report["plan"]["tasks"]
    heading = ("✅ Selected tasks passed" if report["passed"] else "❌ Build failed")
    if not selected:
        heading = "⏭️ No build tasks selected"
    lines = ["## " + heading, table(("Property", "Value"), [
        ("Revision", metadata.get("revision")), ("Scope", report["request"]["scope"]),
        ("Selection reason", metadata.get("selection_reason")), ("Workers", metadata.get("workers")),
        ("Named target", metadata.get("target")), ("Target mode", metadata.get("target_mode")),
        ("Software policy", metadata.get("build_policy")), ("Documentation policy", metadata.get("documentation_policy")),
        ("Publication policy", metadata.get("publication_policy")), ("Publication state", metadata.get("publication_state")),
        ("Changed paths", len(report["request"].get("changed_paths", []))),
    ]), "### Tasks", table(("Task", "Result", "Duration", "Detail"), [
        (task.value, results[task.value]["status"], duration(results[task.value]["duration_s"]),
         results[task.value].get("reason") or "") if task.value in results else
        (task.value, "missing result" if task.value in selected else "not selected", "—", "")
        for task in Task
    ]), "### Timing", table(("Phase", "Duration"), [
        (name, duration(seconds)) for name, seconds in report["timing_s"].items()
    ]), "Total is the Python invocation, not the complete GitHub job duration. Parallel tasks can overlap.",
        "### Test results"]
    rows = [(record["suite"], *((record["counts"][key] for key in ("passed", "failed", "errors", "skipped"))
              if record["counts"] is not None else ("—",) * 4), record["evidence"])
            for record in (records if records is not None else test_evidence(root, report))]
    lines.append(table(("Suite", "Passed", "Failed", "Errors", "Skipped", "Evidence"), rows))
    lines += ["### Produced files", table(("Output", "Bytes / status"), [
        *[(name, info["size"]) for name, info in report.get("wheels", {}).items()],
        ("Documentation site", "generated" if any((root / name).is_file() for name in ("documentation/index.html", "site/index.html")) else "not available"),
        ("Logs and test reports", "see artifact upload step"),
    ])]
    staged = read_json(output / "staged/stage.json")
    if staged:
        lines += ["### Promotion staging", table(("Revision", "Wheels", "Duration"),
                  [(staged["revision"], len(staged["wheels"]), duration(staged["duration_s"]))])]
    benchmark = read_json(output / "benchmark/benchmark.json")
    if benchmark:
        lines += ["### Performance comparison",
                  "Completed comparison." if benchmark["passed"] else "Comparison failed.",
                  table(("Workers", "Median execution"), [(workers, duration(seconds))
                       for workers, seconds in benchmark.get("median_execution_s", {}).items()])]
    return lines


def command_summary(output: Path) -> list[str]:
    """Describe actual remote operation results, not an assumed downstream outcome."""
    report = read_json(evidence_root(output, "command") / "command.json")
    if report is None:
        return ["## ⚠️ Command evidence unavailable", "See the preceding workflow steps."]
    request = report.get("request", {})
    action = request.get("action", "unavailable")
    result = report.get("result", {})
    lines = ["## " + ("✅ Command completed" if report["status"] == "success" else "❌ Command failed"),
             table(("Property", "Value"), [
                 ("Action", action), ("Arguments", " ".join(request.get("args", []))),
                 ("Actor", report.get("actor")), ("Status", report["status"]),
                 ("Handler revision", report.get("handler_revision")),
                 ("Duration", duration(report.get("duration_s"))),
             ])]
    if action == "cleanup":
        lines += ["### Branch decisions", table(("Branch", "Result", "Reason", "PR"), [
            (r["name"], r["status"], r["reason"], r.get("merged_pr")) for r in result.get("branches", [])
        ])]
    elif action == "merge":
        lines += ["### Merge", table(("Property", "Value"), [(key, result.get(key))
                  for key in ("number", "target", "method", "head_sha", "merge_sha")])]
        if result.get("verification"):
            lines.append("Verification build requested separately; its result is not yet known.")
    elif action == "job" and result.get("state") == "requested":
        lines += ["### Job requested — not yet verified", table(("Property", "Value"),
                  [(key, result.get(key)) for key in ("branch", "pr", "revision")])]
    elif action == "build" and result.get("state") == "requested":
        lines += ["### Build requested — not yet verified", table(("Property", "Value"),
                  [(key, result.get(key)) for key in ("branch", "scope", "revision")])]
    elif action == "release":
        lines += ["### Release", table(("Property", "Value"), [(key, result.get(key))
                  for key in ("status", "tag", "revision", "run_id", "artifact", "release_url")]),
                  table(("Wheel", "Bytes", "SHA-256"), [(name, info["size"], info["sha256"])
                  for name, info in result.get("wheels", {}).items()])]
    elif action == "timing":
        lines += ["### Observed job durations", table(("Job", "Result", "Duration"),
                  [(job["name"], job.get("conclusion"), duration(job.get("duration_s")))
                   for job in result.get("jobs", [])])]
    errors = [report.get("error"), result.get("error"), *result.get("errors", [])]
    if any(errors):
        lines += ["### Errors", table(("Detail",), [(error,) for error in errors if error])]
    return lines


def report(output: Path, kind: str, *, job_status: str = "local",
           github_summary: Path | None = None) -> str:
    """Save identical Markdown locally and optionally in the native job summary.

    Job status is a snapshot before report generation and artifact upload.
    Missing evidence is reported explicitly even after an early step failure.
    """
    lines = ["# CI run report", table(("Context", "Value"), [
        ("Event", os.getenv("GITHUB_EVENT_NAME", "local")),
        ("Ref", os.getenv("GITHUB_REF", "local")),
        ("Run / attempt", f"{os.getenv('GITHUB_RUN_ID', 'local')} / {os.getenv('GITHUB_RUN_ATTEMPT', '—')}"),
        ("Job status before reporting", job_status),
    ])]
    try:
        if kind == "build":
            root = evidence_root(output, "build")
            run = read_json(root / "run.json")
            records = test_evidence(root, run) if run is not None else None
            if records is not None:
                (output / "reports").mkdir(parents=True, exist_ok=True)
                (output / "reports/test-counts.json").write_text(
                    json.dumps({"suites": records}, indent=2) + "\n", encoding="utf-8")
            lines.extend(build_summary(output, records))
        else:
            lines.extend(command_summary(output))
    except (KeyError, TypeError, ValueError) as exc:
        lines.extend(["## ⚠️ Incomplete evidence", table(("Detail",), [(str(exc),)])])
    lines.append("See the Actions artifact upload step for retention status and full evidence.")
    text = "\n\n".join(lines) + "\n"
    (output / "reports").mkdir(parents=True, exist_ok=True)
    (output / "reports/summary.md").write_text(text, encoding="utf-8")
    if kind == "build" and (output / "run.json").is_file():
        write_manifest(output)
    if github_summary is not None:
        with github_summary.open("a", encoding="utf-8") as file:
            file.write(text)
    return text


def report_cli(argv: list[str]) -> int:
    """Render existing evidence without running any build or external command."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n---\n", 1)[0], prog="python -m ci report")
    parser.add_argument("--kind", choices=("build", "command"), default="build")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--job-status", default="local")
    args = parser.parse_args(argv)
    summary = os.getenv("GITHUB_STEP_SUMMARY")
    print(report(args.output, args.kind, job_status=args.job_status,
                 github_summary=Path(summary) if summary else None))
    return 0
