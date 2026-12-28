"""
---
kind: implementation
component: summary
purpose: >-
  Render recorded CI job and command results, workflow exits and native test counts as Markdown.
  Escape table values and show when results or counts are missing.
context:
  architecture: ci/docs/architecture/execution.md
  requirements: ci/docs/design/summary.yml
---
"""

import json
import os
from pathlib import Path

from ..storage.workflow_evidence import validate_workflow_results
from .build_trigger import escape_cell as cell
from .build_trigger import render_trigger
from .layout import evidence_root
from .test_results import COUNT_FIELDS, SUITE_LABELS, valid_test_suites
from .test_results import junit_counts as junit_counts
from .test_results import valid_test_counts as valid_test_counts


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
        suites = evidence.get("test_suites")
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
            *self._workflow_report(),
            "## Native test reports",
            table(
                ("Passed", "Failed", "Errors", "Skipped"),
                [
                    tuple(counts[key] for key in COUNT_FIELDS)
                    if valid_test_counts(counts)
                    else (None,) * 4
                ],
            ),
            *self._suite_report(suites, counts),
        ]

    def _workflow_report(self) -> list[str]:
        """Display each requested workflow's recorded exit and declared output paths.

        Implements summary-01.

        A missing marker does not establish that a workflow started. A start
        marker without an exit code does not establish its result. Do not
        infer either from the combined Woodpecker exit code.
        """
        names = self.evidence.get("workflows")
        if (
            not isinstance(names, list)
            or not names
            or not all(isinstance(name, str) for name in names)
            or len(names) != len(set(names))
        ):
            return []
        try:
            if "workflow_evidence_error" in self.evidence:
                raise ValueError("Invalid workflow evidence")
            results = validate_workflow_results(names, self.evidence.get("workflow_results", {}))
            if self.evidence.get("exit_code") == 0 and any(
                result["exit_code"] != 0 for result in results.values()
            ):
                raise ValueError("Workflow result contradicts successful job")
        except ValueError:
            return ["## Workflow results", "Workflow result evidence unavailable."]
        rows = []
        for name in names:
            result = results.get(name)
            if result is None:
                rows.append((name, "unavailable", None, None))
                continue
            code = result["exit_code"]
            status = (
                "started; result unavailable"
                if code is None
                else ("passed" if code == 0 else "failed")
            )
            rows.append((name, status, code, ", ".join(result["paths"]) or None))
        return [
            "## Workflow results",
            table(("Workflow", "Result", "Exit code", "Declared output paths"), rows),
        ]

    @staticmethod
    def _suite_report(suites: object, counts: object) -> list[str]:
        """Show separate counts when the saved report contains valid suite data."""
        if suites is None or suites == {}:
            return []
        if not valid_test_suites(suites, counts):
            return ["Test-suite breakdown unavailable."]
        rows = []
        for key, label in SUITE_LABELS.items():
            if key not in suites:
                continue
            result = suites[key]
            values = (
                tuple(result[field] for field in COUNT_FIELDS)
                if result is not None
                else (None,) * 4
            )
            rows.append((label, *values))
        return [
            "### Tests by suite",
            "Only produced native reports are listed.",
            table(("Suite", "Passed", "Failed", "Errors", "Skipped"), rows),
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
