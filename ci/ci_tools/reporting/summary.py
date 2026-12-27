"""
---
kind: implementation
component: summary
purpose: >-
  Render retained job and command evidence as Markdown and count native JUnit results. Escape
  external data in tables; distinguish unobserved values from zero and requested work from
  completed work.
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
    """Check the shared native test count contract without inventing missing counts."""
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
    """Report observed seconds without inventing missing intervals."""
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
    """Read an existing evidence object, or mark unavailable evidence."""
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else None
    except (OSError, ValueError):
        return None


def job_summary(evidence: dict) -> list[str]:
    """Describe the observed job outcome without inventing step results.

    Implements summary-01.
    """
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


def command_summary(report: dict | None) -> list[str]:
    """Describe actual remote operation results, not an assumed downstream outcome.

    Implements summary-02.
    """
    if report is None:
        return ["## ⚠️ Command evidence unavailable", "See the preceding workflow steps."]
    request = report.get("request", {})
    result = report.get("result", {})
    if report.get("status") not in ("success", "failed") or not all(
        isinstance(value, dict) for value in (request, result)
    ):
        raise ValueError("Invalid command evidence")
    action = request.get("action", "unavailable")
    lines = [
        "## " + ("✅ Command completed" if report["status"] == "success" else "❌ Command failed"),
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
    if action == "cleanup":
        lines += [
            "### Branch decisions",
            table(
                ("Branch", "Result", "Reason", "PR"),
                [
                    (r["name"], r["status"], r["reason"], r.get("merged_pr"))
                    for r in result.get("branches", [])
                ],
            ),
        ]
    elif action == "merge":
        lines += [
            "### Merge",
            table(
                ("Property", "Value"),
                [
                    (key, result.get(key))
                    for key in ("number", "target", "method", "head_sha", "merge_sha")
                ],
            ),
        ]
        if result.get("verification"):
            lines.append("Verification build requested separately; its result is not yet known.")
    elif action == "job" and result.get("state") == "requested":
        lines += [
            "### Job requested — not yet verified",
            table(
                ("Property", "Value"),
                [(key, result.get(key)) for key in ("branch", "pr", "revision")],
            ),
        ]
    elif action == "release":
        lines += [
            "### Release",
            table(
                ("Property", "Value"),
                [
                    (key, result.get(key))
                    for key in ("status", "tag", "revision", "run_id", "artifact", "release_url")
                ],
            ),
            table(
                ("Wheel", "Bytes", "SHA-256"),
                [
                    (name, info["size"], info["sha256"])
                    for name, info in result.get("wheels", {}).items()
                ],
            ),
        ]
    elif action == "build":
        lines += [
            "### Build output",
            table(
                ("Branch", "SHA"),
                [
                    (branch, snapshot["sha"])
                    for branch, snapshot in result.get("snapshots", {}).items()
                ],
            ),
        ]
    elif action == "timing":
        lines += [
            "### Observed job durations",
            table(
                ("Job", "Result", "Duration"),
                [
                    (job["name"], job.get("conclusion"), duration(job.get("duration_s")))
                    for job in result.get("jobs", [])
                ],
            ),
        ]
    errors = [report.get("error"), result.get("error"), *result.get("errors", [])]
    if any(errors):
        lines += ["### Errors", table(("Detail",), [(error,) for error in errors if error])]
    return lines


def report(
    output: Path, kind: str, *, job_status: str = "local", github_summary: Path | None = None
) -> str:
    """Save identical Markdown locally and optionally in the native job summary.

    Implements summary-02.

    Job status is a snapshot before report generation and artifact upload.
    Missing evidence is reported explicitly even after an early step failure.
    """
    command = (
        read_json(evidence_root(output, "command") / "command.json") if kind == "command" else None
    )
    request = (command or {}).get("request") or {}
    command_text = (command or {}).get("command_text")
    if (
        command_text is None
        and isinstance(request, dict)
        and isinstance(request.get("action"), str)
    ):
        args = request.get("args", [])
        if isinstance(args, list) and all(isinstance(arg, str) for arg in args):
            command_text = " ".join(("/ci", request["action"], *args))
    lines = [
        "# CI run report",
        table(
            ("Context", "Value"),
            [
                *([("Command", command_text or "unavailable")] if kind == "command" else []),
                ("Event", os.getenv("GITHUB_EVENT_NAME", "local")),
                ("Ref", os.getenv("GITHUB_REF", "local")),
                (
                    "Run / attempt",
                    f"{os.getenv('GITHUB_RUN_ID', 'local')} / {os.getenv('GITHUB_RUN_ATTEMPT', '—')}",
                ),
                ("Job status before reporting", job_status),
            ],
        ),
    ]
    try:
        if kind == "job":
            evidence = read_json(output / "job.json")
            lines.extend(
                job_summary(evidence) if evidence is not None else ["Job evidence unavailable."]
            )
        else:
            lines.extend(command_summary(command))
    except (KeyError, TypeError, ValueError) as exc:
        lines.extend(["## ⚠️ Incomplete evidence", table(("Detail",), [(str(exc),)])])
    lines.append("See the Actions artifact upload step for retention status and full evidence.")
    text = "\n\n".join(lines) + "\n"
    if kind == "command":
        (output / "reports").mkdir(parents=True, exist_ok=True)
        (output / "reports/summary.md").write_text(text, encoding="utf-8")
    if github_summary is not None:
        with github_summary.open("a", encoding="utf-8") as file:
            file.write(text)
    return text


def report_cli(argv: list[str]) -> int:
    """Render existing evidence without running any build or external command."""
    # The stable command listener has only Python, not the documentation loader.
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
