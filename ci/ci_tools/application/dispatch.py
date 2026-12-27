"""
---
kind: implementation
component: application
purpose: "Start GitHub workflows using checked source and named inputs."
context:
  architecture: ci/docs/architecture/commands.md
---
"""

import base64
import json
import subprocess
from dataclasses import dataclass

from ..execution.job_selection import parse_selection
from ..repository.github import gh_json
from .model import JobMode


@dataclass(frozen=True)
class WorkflowDispatch:
    """One GitHub workflow request and its named inputs."""

    repository: str
    workflow: str
    ref: str
    inputs: dict[str, str]

    def run(self) -> None:
        """Pass each input to gh as a separate argument, without a shell."""
        command = [
            "gh",
            "workflow",
            "run",
            self.workflow,
            "--repo",
            self.repository,
            "--ref",
            self.ref,
        ]
        for name, value in self.inputs.items():
            command.extend(("-f", f"{name}={value}"))
        subprocess.run(command, check=True, capture_output=True, text=True)


@dataclass(frozen=True)
class JobDispatch:
    """Start a CI job at an already resolved source commit."""

    repository: str
    branch: str
    revision: str
    pr: int | None
    mode: JobMode = JobMode.STANDARD
    selection: str | None = None
    origin: dict | None = None

    def __post_init__(self) -> None:
        main_mode_invalid = self.branch == "main" and self.mode is not JobMode.STANDARD
        selected = self.mode is JobMode.SELECTION
        if main_mode_invalid or selected != (self.selection is not None):
            raise ValueError("Incompatible job selection")
        if self.selection is not None:
            parse_selection(self.selection)

    def _can_forward_origin(self) -> bool:
        if self.origin is None:
            return False
        if self.branch != "main":
            return True
        # MAIN may still use the workflow from before build_origin was added.
        workflow = gh_json(
            "api",
            f"repos/{self.repository}/contents/.github/workflows/ci.yml?ref={self.revision}",
        )
        source = base64.b64decode(workflow["content"]).decode("utf-8")
        return "\n      build_origin:" in source

    def run(self) -> dict:
        """Dispatch the requested job and report the inputs, not a build result.

        Implements commands-06.
        Implements commands-09.
        """
        main = self.branch == "main"
        target = "job" if self.mode is JobMode.STANDARD else self.mode.value
        inputs = {"target": "main" if main else target, "expected_revision": self.revision}
        if not main:
            inputs.update(source_branch=self.branch, pr=str(self.pr or ""))
        if self.selection is not None:
            inputs["selection"] = self.selection
        forward = self._can_forward_origin()
        if forward:
            inputs["build_origin"] = json.dumps(self.origin, separators=(",", ":"))
        WorkflowDispatch(self.repository, "ci.yml", "main" if main else "commands", inputs).run()
        report = {
            "branch": self.branch,
            "revision": self.revision,
            "pr": self.pr,
            "mode": self.mode.value,
            "state": "requested",
        }
        if self.selection is not None:
            report["selection"] = self.selection
        if self.origin is not None:
            report["origin_forwarded"] = forward
        return report
