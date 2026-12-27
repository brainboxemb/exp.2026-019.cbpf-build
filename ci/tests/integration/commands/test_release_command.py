"""
---
kind: tests
component: command-integration
purpose: Prepare or draft a release using the verified MAIN build artifacts.
tests: [ci/ci_tools/cli.py, ci/ci_tools/application/application.py, ci/ci_tools/commands/dispatcher.py]
context:
  architecture: ci/docs/architecture/execution.md
---
"""

# Run the real CLI and application with the shared mock CI environment.
# Git operations use a temporary local repository; GitHub and Woodpecker are simulated.

import json

import pytest

from ci.ci_tools.cli import main


@pytest.mark.parametrize("mode", ["prepare", "draft"])
def test_release_command_from_retained_main_output(mock_ci, mode):
    """Prepare or draft a release through the owner command from retained MAIN output.

    Scenario:
    - Execute the fixture MAIN job with two version 0.1.0 wheels and one test report.
    - Stage its output locally, then retain it as separate GitHub artifacts.
    - Simulate a successful MAIN run and submit release prepare or draft for that SHA.
    - Expect the original two wheels and the appropriate report. Only draft may
      request release creation, after verifying an existing tag. Neither rebuilds.
    """
    repo, rev = mock_ci.repository, mock_ci.revision
    output = mock_ci.build(branch="main", request=".ci/main.yml")
    staged = mock_ci.root / "staged"
    assert main(["stage", "--source", str(output), "--output", str(staged), "--revision", rev]) == 0
    mock_ci.retain_artifacts(output)
    base = f"repos/{repo}/actions/runs/42/attempts/1"
    mock_ci.expect_gh("api", base, response=mock_ci.completed_run(branch="main"))
    mock_ci.expect_gh(
        "api",
        base + "/jobs?per_page=100",
        response={
            "total_count": 1,
            "jobs": [
                {
                    "name": "Build and test",
                    "id": 7,
                    "run_id": 42,
                    "run_attempt": 1,
                    "status": "completed",
                    "conclusion": "success",
                    "completed_at": "2026-01-01T10:00:20Z",
                    "steps": [
                        {"name": "Execute selected job", "conclusion": "success"},
                        {"name": "Store build and context", "conclusion": "success"},
                    ],
                }
            ],
        },
    )
    release = mock_ci.checkout / "build/commands/100-1/release"
    if mode == "draft":
        mock_ci.git(mock_ci.checkout, "tag", "v0.1.0", rev)
        mock_ci.expect_gh(
            "api",
            f"repos/{repo}/git/ref/tags/v0.1.0",
            response={"object": {"type": "commit", "sha": rev}},
        )
        notes = release.parent / "release-notes.md"
        assets = [
            str(release / "staged" / name)
            for name in (
                "products/ci/fixture-0.1.0-py3-none-any.whl",
                "products/library/fixture-0.1.0-py3-none-any.whl",
                "job.json",
                "stage.json",
                "manifest.json",
            )
        ]

        def create_draft():
            assert f"Verified MAIN commit: {rev}" in notes.read_text()
            assert all(
                (release / "staged" / name).is_file()
                for name in ("job.json", "stage.json", "manifest.json")
            )
            return b"https://github.com/owner/repo/releases/tag/v0.1.0\n"

        mock_ci.expect_gh(
            "release",
            "create",
            "v0.1.0",
            "--repo",
            repo,
            "--verify-tag",
            "--draft",
            "--notes-file",
            str(notes),
            *assets,
            response=create_draft,
        )
    result = mock_ci.submit(f"/ci release {mode} 42 1 {rev} v0.1.0")["result"]
    assert result["status"] == ("prepared" if mode == "prepare" else "draft")
    assert result["revision"] == rev and len(result["wheels"]) == 2
    for name in result["wheels"]:
        assert (release / "staged" / name).read_bytes() == (staged / name).read_bytes()
    assert json.loads((release / "release.json").read_text()) == result
    assert len(mock_ci.native_calls) == 1
    writes = [call for call in mock_ci.gh_calls if call[:2] == ("release", "create")]
    assert len(writes) == int(mode == "draft")
    if mode == "draft":
        assert result["release_url"] == "https://github.com/owner/repo/releases/tag/v0.1.0"
