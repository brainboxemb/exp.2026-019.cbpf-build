"""
---
kind: implementation
component: summary
purpose: >-
  Read CI job and command results, write Markdown reports and count JUnit test results.
  Escape table values and show when results or counts are missing.
context:
  architecture: ci/docs/architecture/execution.md
  requirements: ci/docs/design/summary.yml
---
"""

import argparse
import json
import os
from pathlib import Path
from xml.etree import ElementTree

from ..documentation.header import module_purpose
from .build_trigger import escape_cell as cell
from .build_trigger import render_trigger
from .layout import evidence_root

COUNT_FIELDS = ("passed", "failed", "errors", "skipped")


def valid_test_counts(value: object) -> bool:
    """Check that all four test counts are present and are nonnegative integers."""
    return (
        isinstance(value, dict)
        and set(value) == set(COUNT_FIELDS)
        and all(type(number) is int and number >= 0 for number in value.values())
    )


def table(headers: tuple[str, ...], rows) -> str:
    """Create one Markdown table with escaped data cells."""
    return "\n".join(
        [
            "| " + " | ".join(headers) + " |",
            "| " + " | ".join("---" for _ in headers) + " |",
            *("| " + " | ".join(map(cell, row)) + " |" for row in rows),
        ]
    )


def duration(value: float | None) -> str:
    """Format seconds, or show a dash when a timing is missing."""
    return "—" if value is None else f"{value:.3f} s"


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


def read_json(path: Path) -> dict | None:
    """Read a JSON dictionary, returning None if the file is missing or invalid."""
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else None
    except (OSError, ValueError):
        return None


class JobReport:
    """Render the result of one Woodpecker invocation."""

    def __init__(self, evidence: dict) -> None:
        self.evidence = evidence

    def render(self) -> list[str]:
        """Show recorded outcomes and counts, never infer missing results.

        Implements summary-01.
        """
        evidence = self.evidence
        counts = evidence.get("test_counts")
        trigger = evidence.get("build_trigger")
        passed, code = evidence.get("passed"), evidence.get("exit_code")
        result = "unavailable"
        if passed is False:
            result = "failed"
        elif passed is True and type(code) is int and code == 0:
            result = "passed"
        workflows = evidence.get("workflows")
        names = (
            ", ".join(workflows)
            if isinstance(workflows, list) and all(isinstance(name, str) for name in workflows)
            else None
        )
        return [
            *([render_trigger(trigger)] if isinstance(trigger, dict) else []),
            "## Woodpecker job",
            table(
                ("Property", "Value"),
                [
                    ("Revision", evidence.get("revision")),
                    ("PR", evidence.get("pr")),
                    ("Workflows", names),
                    ("Result", result),
                    ("Exit code", evidence.get("exit_code")),
                    ("Invocation seconds", evidence.get("duration_s")),
                    ("Error", evidence.get("error")),
                ],
            ),
            "## Native test reports",
            table(
                ("Passed", "Failed", "Errors", "Skipped"),
                [
                    tuple(counts[key] for key in COUNT_FIELDS)
                    if valid_test_counts(counts)
                    else (None,) * 4
                ],
            ),
        ]


class CommandReport:
    """Render the command and its result without executing anything."""

    def __init__(self, evidence: dict | None) -> None:
        self.evidence = evidence

    @property
    def command_text(self) -> str | None:
        """Read the original command, or reconstruct it from older report fields."""
        evidence = self.evidence or {}
        text = evidence.get("command_text")
        request = evidence.get("request") or {}
        if text is None and isinstance(request, dict) and isinstance(request.get("action"), str):
            args = request.get("args", [])
            if isinstance(args, list) and all(isinstance(arg, str) for arg in args):
                text = " ".join(("/ci", request["action"], *args))
        return text

    def render(self) -> list[str]:
        """Show the command result, not the result of a downstream build.

        Implements summary-02.
        """
        if self.evidence is None:
            return ["## ⚠️ Command evidence unavailable", "See the preceding workflow steps."]
        report = self.evidence
        request = report.get("request", {})
        result = report.get("result", {})
        if report.get("status") not in ("success", "failed") or not all(
            isinstance(value, dict) for value in (request, result)
        ):
            raise ValueError("Invalid command evidence")
        title = "✅ Command completed" if report["status"] == "success" else "❌ Command failed"
        lines = [
            "## " + title,
            table(
                ("Property", "Value"),
                [
                    ("Actor", report.get("actor")),
                    ("Status", report["status"]),
                    ("Handler revision", report.get("handler_revision")),
                    ("Duration", duration(report.get("duration_s"))),
                ],
            ),
        ]
        lines.extend(self._render_result(request.get("action"), result))
        errors = [report.get("error"), result.get("error"), *result.get("errors", [])]
        if any(errors):
            lines += ["### Errors", table(("Detail",), [(error,) for error in errors if error])]
        return lines

    @staticmethod
    def _properties(result: dict, *keys: str) -> str:
        return table(("Property", "Value"), [(key, result.get(key)) for key in keys])

    def _render_result(self, action: str | None, result: dict) -> list[str]:
        match action:
            case "cleanup":
                return [
                    "### Branch decisions",
                    table(
                        ("Branch", "Result", "Reason", "PR"),
                        [
                            (r["name"], r["status"], r["reason"], r.get("merged_pr"))
                            for r in result.get("branches", [])
                        ],
                    ),
                ]
            case "merge":
                lines = [
                    "### Merge",
                    self._properties(result, "number", "target", "method", "head_sha", "merge_sha"),
                ]
                if result.get("verification"):
                    lines.append(
                        "Verification build requested separately; its result is not yet known."
                    )
                return lines
            case "job" if result.get("state") == "requested":
                return [
                    "### Job requested — not yet verified",
                    self._properties(result, "branch", "pr", "revision"),
                ]
            case "release":
                return [
                    "### Release",
                    self._properties(
                        result, "status", "tag", "revision", "run_id", "artifact", "release_url"
                    ),
                    table(
                        ("Wheel", "Bytes", "SHA-256"),
                        [
                            (name, info["size"], info["sha256"])
                            for name, info in result.get("wheels", {}).items()
                        ],
                    ),
                ]
            case "build":
                return [
                    "### Build output",
                    table(
                        ("Branch", "SHA"),
                        [
                            (branch, snapshot["sha"])
                            for branch, snapshot in result.get("snapshots", {}).items()
                        ],
                    ),
                ]
            case "timing":
                return [
                    "### Observed job durations",
                    table(
                        ("Job", "Result", "Duration"),
                        [
                            (job["name"], job.get("conclusion"), duration(job.get("duration_s")))
                            for job in result.get("jobs", [])
                        ],
                    ),
                ]
        return []


class RunReport:
    """Read one output directory and write its Markdown report."""

    def __init__(self, output: Path, kind: str, *, job_status: str = "local") -> None:
        self.output = output
        self.kind = kind
        self.job_status = job_status

    def render(self) -> str:
        """Render the native run context followed by its saved job or command result.

        Implements summary-02.
        """
        command = CommandReport(
            read_json(evidence_root(self.output, "command") / "command.json")
            if self.kind == "command"
            else None
        )
        rows = []
        if self.kind == "command":
            rows.append(("Command", command.command_text or "unavailable"))
        rows.extend(
            [
                ("Event", os.getenv("GITHUB_EVENT_NAME", "local")),
                ("Ref", os.getenv("GITHUB_REF", "local")),
                (
                    "Run / attempt",
                    f"{os.getenv('GITHUB_RUN_ID', 'local')} / {os.getenv('GITHUB_RUN_ATTEMPT', '—')}",
                ),
                ("Job status before reporting", self.job_status),
            ]
        )
        lines = ["# CI run report", table(("Context", "Value"), rows)]
        try:
            if self.kind == "job":
                evidence = read_json(self.output / "job.json")
                lines.extend(
                    JobReport(evidence).render()
                    if evidence is not None
                    else ["Job evidence unavailable."]
                )
            else:
                lines.extend(command.render())
        except (KeyError, TypeError, ValueError) as exc:
            lines.extend(["## ⚠️ Incomplete evidence", table(("Detail",), [(str(exc),)])])
        lines.append("See the Actions artifact upload step for retention status and full evidence.")
        return "\n\n".join(lines) + "\n"

    def write(self, github_summary: Path | None = None) -> str:
        """Write the command summary and optionally append to the Actions Summary."""
        text = self.render()
        if self.kind == "command":
            (self.output / "reports").mkdir(parents=True, exist_ok=True)
            (self.output / "reports/summary.md").write_text(text, encoding="utf-8")
        if github_summary is not None:
            with github_summary.open("a", encoding="utf-8") as file:
                file.write(text)
        return text


def report(
    output: Path, kind: str, *, job_status: str = "local", github_summary: Path | None = None
) -> str:
    """Render the saved run and write its requested report files."""
    return RunReport(output, kind, job_status=job_status).write(github_summary)


def report_cli(argv: list[str]) -> int:
    """Read saved results and print the report without starting a build."""
    # The command listener runs without PyYAML. Load YAML help text only for --help.
    description = module_purpose(__doc__) if "-h" in argv or "--help" in argv else None
    parser = argparse.ArgumentParser(description=description, prog="python -m ci report")
    parser.add_argument("--kind", choices=("job", "command"), default="job")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--job-status", default="local")
    args = parser.parse_args(argv)
    summary = os.getenv("GITHUB_STEP_SUMMARY")
    print(
        report(
            args.output,
            args.kind,
            job_status=args.job_status,
            github_summary=Path(summary) if summary else None,
        )
    )
    return 0
