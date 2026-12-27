"""
---
kind: tests
component: application
purpose: Check that dispatch objects keep their own workflow arguments.
tests: [ci/ci_tools/application/dispatch.py]
context:
  architecture: ci/docs/architecture/commands.md
---
"""

# Call two dispatch objects and capture the external gh command for each.
# No actual GitHub workflow is started.

from unittest.mock import patch

from ci.ci_tools.application.dispatch import JobDispatch
from ci.ci_tools.application.model import JobMode

REV = "a" * 40
REPO = "owner/repo"


def test_job_dispatch_objects_keep_inputs_separate():
    """commands-06, commands-09: Each dispatch uses only its own source and inputs."""
    first = JobDispatch(REPO, "dev", REV, None, JobMode.SELECTION, "ci-pytest context")
    second = JobDispatch("other/repo", "feature/topic", "b" * 40, 7, JobMode.CUSTOM)
    with patch("ci.ci_tools.application.dispatch.subprocess.run") as run:
        result_a = first.run()
        result_b = second.run()
    assert result_a["mode"] == "selection"
    assert result_b["mode"] == "custom"
    assert run.call_args_list[0].args[0] == [
        "gh",
        "workflow",
        "run",
        "ci.yml",
        "--repo",
        REPO,
        "--ref",
        "commands",
        "-f",
        "target=selection",
        "-f",
        f"expected_revision={REV}",
        "-f",
        "source_branch=dev",
        "-f",
        "pr=",
        "-f",
        "selection=ci-pytest context",
    ]
    assert run.call_args_list[1].args[0] == [
        "gh",
        "workflow",
        "run",
        "ci.yml",
        "--repo",
        "other/repo",
        "--ref",
        "commands",
        "-f",
        "target=custom",
        "-f",
        "expected_revision=" + "b" * 40,
        "-f",
        "source_branch=feature/topic",
        "-f",
        "pr=7",
    ]
