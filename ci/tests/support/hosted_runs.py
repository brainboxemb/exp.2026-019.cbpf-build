"""
---
kind: test_support
component: hosted-runs
purpose: Create retained build files and register trusted controller run responses.
subject: ci/tests
context:
  architecture: ci/docs/architecture/publication.md
---
"""

import json

from ci.ci_tools.storage.artifacts import wheel_manifest
from ci.ci_tools.storage.manifest import write_manifest
from ci.ci_tools.storage.run_record import LEGACY_TASKS


def legacy_publication_files(root, *, revision):
    """Create retained legacy build output with wheels, website and a matching manifest."""
    root.mkdir()
    for name in ("products/ci/ci.whl", "products/library/lib.whl", "documentation/index.html"):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(name)
    metadata = {
        "repository": "owner/repo",
        "run_id": "42",
        "run_attempt": "1",
        "event": "push",
        "ref": "refs/heads/dev",
        "revision": revision,
        "source_state": "clean",
        "publication_policy": "full",
        "publication_environment": "dev",
    }
    (root / "run.json").write_text(
        json.dumps(
            {
                "metadata": metadata,
                "passed": True,
                "plan": {"tasks": list(LEGACY_TASKS)},
                "results": [
                    {"task": t, "status": "passed", "exit_code": 0, "duration_s": 0.1}
                    for t in LEGACY_TASKS
                ],
                "timing_s": {"total": 0.6},
                "wheels": wheel_manifest(root),
            }
        )
    )
    write_manifest(root)


def expect_dev_run(mock_ci, run=42, *, event="workflow_dispatch"):
    """Register a completed DEV attempt from an older direct-source workflow."""
    repo = mock_ci.repository
    producer = mock_ci.completed_run(run=run) | {"event": event}
    mock_ci.expect_gh("api", f"repos/{repo}/actions/runs/{run}/attempts/1", response=producer)


def active_controller(mock_ci):
    """Create or read the real local commit used as the active commands revision."""
    remote, checkout = mock_ci.remote, mock_ci.checkout
    if not any(line.startswith("commands ") for line in mock_ci.refs().splitlines()):
        tree = mock_ci.git(checkout, "rev-parse", f"{mock_ci.revision}^{{tree}}")
        controller = mock_ci.git(
            checkout, "commit-tree", tree, "-p", mock_ci.revision, "-m", "Command controller"
        )
        mock_ci.git(checkout, "push", str(remote), f"{controller}:refs/heads/commands")
    return mock_ci.git(remote, "rev-parse", "refs/heads/commands")


def source_request(mock_ci, source, run, *, branch="dev", revision=None, pr=0):
    """Write the controller's trusted source request using real local commit identities."""
    repo = mock_ci.repository
    controller = active_controller(mock_ci)
    reports = source / "reports"
    reports.mkdir(exist_ok=True)
    (reports / "request.json").write_text(
        json.dumps(
            {
                "repository": repo,
                "run_id": run,
                "attempt": 1,
                "controller_sha": controller,
                "head_sha": revision or mock_ci.revision,
                "head_branch": branch,
                "requested_pr": pr,
            }
        )
    )


def expect_controller_run(mock_ci, run=42, *, running=False, number=None, outcome="success"):
    """Register a hosted job running on commands for the recorded source request."""
    repo = mock_ci.repository
    controller = mock_ci.git(mock_ci.remote, "rev-parse", "refs/heads/commands")
    endpoint = f"repos/{repo}/actions/runs/{run}/attempts/1"
    status = "in_progress" if running else "completed"
    producer = mock_ci.completed_run(run=run, branch="commands") | {
        "head_sha": controller,
        "run_number": number or run,
        "status": status,
        "conclusion": None if running else outcome,
    }
    mock_ci.expect_gh("api", endpoint, response=producer)
    mock_ci.expect_gh(
        "api",
        endpoint + "/jobs?per_page=100",
        response={
            "total_count": 1,
            "jobs": [
                {
                    "name": "Build and test",
                    "id": run + 100,
                    "run_id": run,
                    "run_attempt": 1,
                    "status": status,
                    "conclusion": None if running else outcome,
                    "completed_at": producer["updated_at"],
                    "steps": [
                        {
                            "name": "Execute selected job",
                            "status": "completed",
                            "conclusion": outcome,
                            "completed_at": producer["updated_at"],
                        },
                        {"name": "Store build and context", "status": status},
                    ],
                }
            ],
        },
    )


def expect_current_dev(mock_ci):
    """Read the actual simulated remote DEV ref for every GitHub source check."""
    mock_ci.expect_gh(
        "api",
        f"repos/{mock_ci.repository}/git/ref/heads/dev",
        response=lambda: {
            "object": {"sha": mock_ci.git(mock_ci.remote, "rev-parse", "refs/heads/dev")}
        },
    )


def downloaded_groups(report):
    """Return the groups transferred from the recorded artifact names."""
    return [item["name"].split("-")[1] for item in report["artifacts"]]
