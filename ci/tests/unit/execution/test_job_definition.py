"""
---
kind: tests
component: job
purpose: Validate job request files without running Woodpecker.
tests: [ci/ci_tools/execution/job.py, ci/ci_tools/execution/definition.py, ci/ci_tools/execution/yaml_loader.py]
context:
  architecture: ci/docs/architecture/job.md
---
"""

# Read configuration from a small temporary directory. Reject malformed or
# unsupported request files before any native workflow or report is created.

import pytest

from ci.ci_tools.execution.job import JobExecution, load_job


@pytest.mark.parametrize(
    "raw_request",
    [
        "workflows: []\nparameters: {}",
        "workflows: [selected, selected]\nparameters: {}",
        "workflows: [../selected]\nparameters: {}",
        "workflows: [missing]\nparameters: {}",
        "workflows: [selected]\nparameters: {JOB_OUTPUT: override}",
        "workflows: [selected]\nparameters: {CI_REPO: override}",
        "workflows: [selected]\nparameters: {SELECTION: 4}",
        "workflows: [selected]\nparameters: {}\nparameters: {}",
    ],
)
def test_invalid_request(job_checkout, raw_request):
    """job-01: Reject invalid requests before native execution."""
    (job_checkout / ".ci/pr.yml").write_text(raw_request)
    with pytest.raises(ValueError):
        load_job(job_checkout)


@pytest.mark.parametrize("request_file", ["job.yml", "ci/jobs/pr.yml", "../job.yml", "other.yml"])
def test_historical_job_files_are_not_executable(job_checkout, tmp_path, request_file):
    """job-03: Only current job definitions can be executed."""
    with pytest.raises(ValueError, match="Unknown job request file"):
        JobExecution(job_checkout, tmp_path / "run", request_file=request_file)
    with pytest.raises(ValueError, match="Unknown job request file"):
        load_job(job_checkout, request_file)
    assert not (tmp_path / "run").exists()
