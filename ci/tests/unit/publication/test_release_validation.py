"""
---
kind: tests
component: release
purpose: Check release run and tag eligibility using controlled GitHub responses.
tests: [ci/ci_tools/publication/release/operation.py]
context:
  architecture: ci/docs/architecture/publication.md
---
"""

from unittest.mock import patch

import pytest

from ci.ci_tools.publication.release.operation import verify_run, verify_tag

REPO = "owner/repo"
REV = "a" * 40


def successful_main(**overrides):
    return {
        "id": 42,
        "run_attempt": 1,
        "head_sha": REV,
        "head_branch": "main",
        "event": "push",
        "status": "completed",
        "conclusion": "success",
        "path": ".github/workflows/ci.yml",
        "repository": {"full_name": REPO},
        "head_repository": {"full_name": REPO},
        **overrides,
    }


def legacy_jobs():
    return {"jobs": [{"name": "Build and test", "steps": []}], "total_count": 1}


def api_for_run(**changes):
    return lambda *args: legacy_jobs() if "/jobs?" in args[-1] else successful_main(**changes)


@pytest.mark.parametrize(
    "changes",
    [
        {"event": "pull_request"},
        {"head_branch": "dev"},
        {"conclusion": "failure"},
        {"run_attempt": 2},
        {"head_sha": "b" * 40},
        {"status": "in_progress"},
        {"head_repository": {"full_name": "other/repo"}},
    ],
)
def test_wrong_run_is_refused(changes):
    """Refuse release evidence that does not identify a valid permanent MAIN run."""
    with (
        patch(
            "ci.ci_tools.publication.release.operation.gh_json",
            side_effect=api_for_run(**changes),
        ),
        pytest.raises(ValueError, match="permanent MAIN"),
    ):
        verify_run(REPO, 42, 1, REV)


def test_wrong_tag_target_is_refused():
    """Refuse a release tag that does not identify the expected source commit."""
    with (
        patch(
            "ci.ci_tools.publication.release.operation.gh_json",
            return_value={"object": {"type": "commit", "sha": "b" * 40}},
        ),
        pytest.raises(ValueError, match="verified MAIN commit"),
    ):
        verify_tag(REPO, "v0.1.0", REV)


def test_full_main_dispatch_is_eligible_for_release():
    """Accept a verified full MAIN workflow dispatch as release input."""
    with patch(
        "ci.ci_tools.publication.release.operation.gh_json",
        side_effect=api_for_run(event="workflow_dispatch"),
    ):
        assert verify_run(REPO, 42, 1, REV)["event"] == "workflow_dispatch"
