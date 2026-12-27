"""
---
kind: implementation
component: summary
purpose: "Write the publication status and GitHub Actions outputs."
context:
  architecture: ci/docs/architecture/publication.md
---
"""

from collections.abc import Mapping
from pathlib import Path


class PublicationReport:
    """Present the result of one storage or Pages operation."""

    def __init__(self, report: dict) -> None:
        self.report = report

    def write(self, environment: Mapping[str, str]) -> None:
        """Write the Pages-ready flag and summary when requested by the runner."""
        report = self.report
        if environment.get("GITHUB_OUTPUT"):
            with Path(environment["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as file:
                file.write(
                    "pages_ready="
                    + (
                        "true"
                        if report["status"] == "success" and report["pages_state"] == "ready"
                        else "false"
                    )
                    + "\n"
                )
        if environment.get("GITHUB_STEP_SUMMARY"):
            with Path(environment["GITHUB_STEP_SUMMARY"]).open("a", encoding="utf-8") as file:
                file.write("## Publication storage result\n\n")
                file.write(f"Status: {report['status']} — Pages: {report['pages_state']}\n\n")
                file.write(
                    f"Publisher revision: {environment.get('PUBLICATION_REVISION', 'unavailable')}\n\n"
                )
                for name, result in report["snapshots"].items():
                    file.write(f"- {name}: `{result['sha']}`\n")
                for artifact in report["artifacts"]:
                    file.write(f"- {artifact['name']}: {artifact['downloaded_bytes']} bytes\n")
                if report["pages_state"] == "disabled":
                    file.write(
                        "\nEnable Pages in repository Settings → Pages → Source: GitHub Actions. "
                        "Then request redeploy. No rebuild is needed.\n"
                    )
