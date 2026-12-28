"""Committed job configuration for the job adapter integration tests."""

import pytest


@pytest.fixture
def job_checkout(mock_ci):
    """Provide the adapter tests with committed workflow files and a real Git HEAD."""
    for name in ("selected", "other"):
        mock_ci.write(f".woodpecker/{name}.yml", "skip_clone: true\nsteps: []\n")
    mock_ci.write(
        ".ci/pr.yml",
        "workflows: [selected]\nparameters: {SELECTION: 'tests/test_one.py::test_a'}\n",
    )
    (mock_ci.checkout / "job.pr.yml").unlink()
    (mock_ci.checkout / "job.dev.yml").unlink()
    mock_ci.git(mock_ci.checkout, "add", "-A")
    mock_ci.git(mock_ci.checkout, "commit", "-m", "Adapter test configuration")
    return mock_ci.checkout
