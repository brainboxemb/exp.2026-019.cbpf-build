"""Resolve named targets against the checked-out revision and trusted PR base.

---
kind: implementation
component: build-selection
purpose: Resolve event defaults and enforce trusted candidate comparison.
subject: ci.ci_tools.adapters.targets
context:
  requirements: ci/docs/requirements/adapters-targets.yml
  design: ci/docs/architecture/execution.md#rules-for-task-selection
  verification: ci/docs/operations.md#run-the-tests
---
"""

from dataclasses import asdict
import subprocess
from pathlib import Path
from collections.abc import Mapping

from .changes import select_request
from ..model import BuildPlan, BuildRequest, Scope, Task
from ..planning.targets import event_key, load, select, Target


def resolve(root: Path, revision: str, env: Mapping[str, str], name: str) -> tuple[BuildRequest, BuildPlan, dict[str, str]]:
    """Resolve repository-root build.yml for the checked-out revision.

    Automatic DEV PRs use the verified base policy when unchanged; missing
    or changed policy requires full verification. Explicit targets are checked
    against the event before publication intent is recorded. No process runs
    other than the native Git comparison and base-policy read.

    Implements adapters-targets-01.
    Implements adapters-targets-02.
    Implements adapters-targets-03.
    """
    candidate = load((root / "build.yml").read_text(encoding="utf-8"))
    comparison, evidence = select_request(root, revision, env)
    automatic = name == "auto"
    if automatic:
        key = event_key(env)
        if key == "pull_request_dev":
            # Use the already fetched parent tree, not another checkout.
            # Missing/changed configuration triggers complete verification.
            if comparison.scope == Scope.CHANGED:
                try:
                    raw = subprocess.check_output(
                        ["git", "show", evidence["comparison_base"] + ":build.yml"],
                        cwd=root, stderr=subprocess.PIPE).decode("utf-8")
                    trusted = load(raw)
                except (OSError, ValueError, subprocess.CalledProcessError):
                    trusted = None
                if trusted is not None and "build.yml" not in comparison.changed_paths:
                    name = trusted.defaults[key]
                    target = trusted.targets[name]
                else:
                    name = "pr-config-verification"
                    target = Target("full", "full", "none")
                    evidence["selection_reason"] = "new or changed base configuration: full verification"
            else:
                name = "pr-comparison-fallback"
                target = Target("full", "full", "none")
        elif key == "pull_request_main":
            # Full verification is mandatory, including candidate configuration.
            name = candidate.defaults[key]
            target = candidate.targets[name]
        else:
            name = candidate.defaults[key]
            target = candidate.targets[name]
    else:
        if name not in candidate.targets:
            raise ValueError(f"Unknown build target: {name}")
        target = candidate.targets[name]
        # Explicit local runs produce local evidence only. Hosted permanent
        # publication intent is valid only for the matching integrated branch.
        if env.get("GITHUB_ACTIONS") == "true" and target.environment:
            branch = env.get("GITHUB_REF_NAME")
            if target.environment == "test" and env.get("GITHUB_EVENT_NAME") != "pull_request":
                raise ValueError("TEST target requires verified PR context")
            if target.environment in ("dev", "main") and (
                branch != target.environment or env.get("GITHUB_EVENT_NAME") not in ("push", "workflow_dispatch")
            ):
                raise ValueError("Permanent target requires matching integrated branch")
    selected = select(target, comparison)
    evidence.update({"target": name, "target_mode": "automatic" if automatic else "explicit",
                     "build_policy": target.build, "documentation_policy": target.documentation,
                     "publication_policy": target.publish, "publication_environment": target.environment or "",
                     "publication_state": "not requested" if target.publish == "none" else "planned only"})
    return comparison, selected, evidence
