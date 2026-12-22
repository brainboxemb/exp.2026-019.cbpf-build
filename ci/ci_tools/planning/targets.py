"""Small, validated repository target configuration; no workflow DSL.

---
kind: implementation
component: build-selection
purpose: Validate permanent build policy and select named task sets.
subject: ci.ci_tools.planning.targets
context:
  requirements: ci/docs/requirements/planning-targets.yml
  design: ci/docs/architecture/execution.md#rules-for-task-selection
  verification: ci/docs/operations.md#run-the-tests
---
"""

from dataclasses import dataclass
import re
from collections.abc import Mapping

import yaml

from ..model import BuildPlan, BuildRequest, Scope, Task
from .planner import plan
from .policy import CI_TASKS, LIBRARY_TASKS, affected_tasks

EVENTS = ("pull_request_dev", "pull_request_main", "push_dev", "push_main")


class UniqueLoader(yaml.SafeLoader):
    """Use PyYAML's safe constructors, rejecting duplicate mapping keys."""


def _mapping(loader, node):
    result = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node)
        if not isinstance(key, str) or key in result:
            raise ValueError("YAML mapping keys must be unique strings")
        result[key] = loader.construct_object(value_node)
    return result


UniqueLoader.add_constructor("tag:yaml.org,2002:map", _mapping)


@dataclass(frozen=True)
class Target:
    """Independent software, documentation and publication policies."""
    build: str
    documentation: str
    publish: str
    environment: str | None = None


@dataclass(frozen=True)
class Configuration:
    """Validated named targets and automatic event defaults."""
    defaults: dict[str, str]
    targets: dict[str, Target]


def load(text: str) -> Configuration:
    """Validate the complete small schema before any task execution.

    Implements planning-targets-01.
    """
    try:
        data = yaml.load(text, Loader=UniqueLoader)
    except yaml.YAMLError as exc:
        raise ValueError("Invalid build.yml") from exc
    if not isinstance(data, dict) or set(data) != {"defaults", "targets"}:
        raise ValueError("Expected defaults and targets mappings")
    defaults, raw = data["defaults"], data["targets"]
    if not isinstance(defaults, dict) or set(defaults) != set(EVENTS) or not isinstance(raw, dict):
        raise ValueError("Invalid event defaults or targets")
    targets = {}
    for name, spec in raw.items():
        if not re.fullmatch(r"[a-z][a-z0-9-]{0,39}", name) or not isinstance(spec, dict):
            raise ValueError("Invalid target name or definition")
        required = {"build", "documentation", "publish"}
        if not required <= set(spec) <= required | {"environment"}:
            raise ValueError(f"{name}: invalid target fields")
        t = Target(**spec)
        if (t.build not in ("affected", "full", "ci", "ci-test", "library", "none")
                or t.documentation not in ("none", "changed", "full")
                or t.publish not in ("none", "report", "documentation", "full")):
            raise ValueError(f"{name}: invalid policy")
        if t.build == "ci-test" and (t.documentation != "none" or t.publish != "none"):
            raise ValueError(f"{name}: ci-test requires no documentation or publication")
        if t.publish == "none":
            if "environment" in spec:
                raise ValueError(f"{name}: unexpected publication environment")
        elif t.environment not in ("test", "dev", "main"):
            raise ValueError(f"{name}: missing or invalid publication environment")
        if t.publish == "full" and (t.build != "full" or t.documentation != "full"):
            raise ValueError(f"{name}: full publication requires full build and documentation")
        if t.publish == "documentation" and t.documentation != "full":
            raise ValueError(f"{name}: documentation publication requires full site")
        if t.environment in ("dev", "main") and t.publish != "full":
            raise ValueError(f"{name}: permanent publication requires full output")
        targets[name] = t
    for event, name in defaults.items():
        if not isinstance(name, str) or name not in targets:
            raise ValueError(f"{event}: undefined target")
        t = targets[name]
        if event == "pull_request_dev":
            if t.build not in ("affected", "full") or t.documentation == "none" or t.environment not in (None, "test"):
                raise ValueError("DEV PR default weakens verification or targets permanent output")
        elif t.build != "full" or t.documentation != "full":
            raise ValueError(f"{event}: full verification required")
        elif event == "pull_request_main" and t.publish != "none":
            raise ValueError("Promotion candidate must not publish")
        elif event.startswith("push_") and t.environment not in (None, event.removeprefix("push_")):
            raise ValueError(f"{event}: wrong publication environment")
    return Configuration(defaults, targets)


def select(target: Target, comparison: BuildRequest) -> BuildPlan:
    """Reuse the existing path policy; select documentation separately.

    Implements planning-targets-02.
    Implements planning-targets-03.
    Implements planning-targets-04.
    """
    if target.build == "affected":
        software = set(plan(comparison).tasks) - {Task.DOCS_BUILD}
    else:
        software = set({"full": CI_TASKS + LIBRARY_TASKS, "ci": CI_TASKS,
                        "ci-test": (Task.CI_UNIT, Task.CI_BDD),
                        "library": LIBRARY_TASKS, "none": ()}[target.build])
    docs_changed = comparison.scope != Scope.CHANGED or any(
        p.startswith("ci/docs/") or p in ("ci/mkdocs.yml", "ci/requirements-docs.txt")
        for p in comparison.changed_paths)
    if target.documentation == "full" or (target.documentation == "changed" and docs_changed):
        software.add(Task.DOCS_BUILD)
    return BuildPlan(tuple(task for task in Task if task in software))


def event_key(env: Mapping[str, str]) -> str:
    """Map automatic events, including exact integrated-revision dispatches."""
    if env.get("GITHUB_EVENT_NAME") == "pull_request":
        return "pull_request_" + env.get("GITHUB_BASE_REF", "")
    if env.get("GITHUB_EVENT_NAME") in ("push", "workflow_dispatch"):
        return "push_" + env.get("GITHUB_REF_NAME", "")
    raise ValueError("Automatic target requires a supported GitHub event")
