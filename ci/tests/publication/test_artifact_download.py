"""
---
kind: tests
component: artifact-download
purpose: "Check selective download and archive extraction without remote writes."
context:
  architecture: ci/docs/architecture/publication.md
---
"""

# Simulate GitHub artifact API responses and downloads using small ZIP files.
# Check exact run/attempt selection, extraction paths and refusal of missing,
# ambiguous, expired or unsafe archives. No network download takes place.

import stat
from zipfile import ZipFile, ZipInfo

import pytest

from ci.ci_tools.storage import artifact_download as adapter


def test_exact_name_download(monkeypatch, tmp_path):
    """Download only the named artifact for the exact run and attempt.

    Scenario:
    - Mock an artifact listing containing build-report-42-2, ID 123, and a ZIP response with
      run.json and reports/summary.md.
    - Download report for owner/repo run 42 attempt 2 to a temporary directory.
    - Expect the exact artifact name and ID, nonzero download size, report contents, and only the
      listing and /123/zip requests.
    """
    requests = []

    def api(*args):
        requests.append(args)
        return {
            "total_count": 1,
            "artifacts": [{"name": "build-report-42-2", "id": 123, "expired": False}],
        }

    def download(args, **kwargs):
        requests.append(args)
        with ZipFile(kwargs["stdout"], "w") as archive:
            archive.writestr("run.json", "{}")
            archive.writestr("reports/summary.md", "report")

    monkeypatch.setattr(adapter, "gh_json", api)
    monkeypatch.setattr(adapter.subprocess, "run", download)
    report = adapter.download_group("owner/repo", 42, 2, "report", tmp_path)
    assert report["name"] == "build-report-42-2"
    assert report["id"] == 123 and report["downloaded_bytes"] > 0
    assert (tmp_path / "reports/summary.md").read_text() == "report"
    assert len(requests) == 2
    assert "name=build-report-42-2" in requests[0][-1]
    assert requests[1][-1].endswith("/123/zip")


@pytest.mark.parametrize(
    "name",
    [
        "../outside",
        "/absolute",
        "reports/../outside",
        "reports/.git/config",
        "products/ci/a.whl",
        "reports/evil\\file",
    ],
)
def test_unsafe_archive_paths(tmp_path, name):
    """Reject unsafe archive paths before extracting any files.

    Scenario:
    - Create a ZIP with one invalid report-group entry: absolute path, parent traversal, .git, a
      wheel from another group, or backslash path.
    - Unpack it as a report artifact.
    - Expect ValueError identifying an unsafe entry and no extraction directory.
    """
    archive = tmp_path / "archive.zip"
    with ZipFile(archive, "w") as output:
        output.writestr(name, "bad")
    with pytest.raises(ValueError, match="Unsafe artifact entry"):
        adapter.unpack(archive, tmp_path / "extracted", "report")
    assert not (tmp_path / "extracted").exists()


def test_archive_rejects_symlink(tmp_path):
    """Reject symbolic links in downloaded artifacts.

    Scenario:
    - Create a ZIP whose reports/link entry has Unix symbolic-link attributes.
    - Unpack as a report artifact.
    - Expect ValueError identifying an unsafe entry.
    """
    archive = tmp_path / "archive.zip"
    with ZipFile(archive, "w") as output:
        entry = ZipInfo("reports/link")
        entry.create_system = 3
        entry.external_attr = (stat.S_IFLNK | 0o777) << 16
        output.writestr(entry, "elsewhere")
    with pytest.raises(ValueError, match="Unsafe artifact entry"):
        adapter.unpack(archive, tmp_path / "extracted", "report")


@pytest.mark.parametrize(
    "entries",
    [
        [],
        [{"name": "build-report-42-1", "id": 1, "expired": True}],
        [{"name": "build-report-42-1", "id": i, "expired": False} for i in (1, 2)],
    ],
)
def test_missing_expired_or_ambiguous(monkeypatch, tmp_path, entries):
    """Refuse missing, expired or ambiguous artifact matches.

    Scenario:
    - Mock the artifact listing for run 42 attempt 1 with no match, an expired match or two
      nonexpired matches.
    - Request its report group.
    - Expect ValueError without calling the download subprocess; the substitute download function
      fails the test if reached.
    """
    monkeypatch.setattr(
        adapter, "gh_json", lambda *args: {"total_count": len(entries), "artifacts": entries}
    )

    def unexpected(*args, **kwargs):
        pytest.fail("No download permitted")

    monkeypatch.setattr(adapter.subprocess, "run", unexpected)
    with pytest.raises(ValueError):
        adapter.download_group("owner/repo", 42, 1, "report", tmp_path)


def test_native_job_report_is_allowed(tmp_path):
    """The report group includes the actual native job record.

    Scenario:
    - Create a report ZIP with job.json and manifest.json.
    - Unpack the report group to a temporary directory.
    - Expect job.json to be extracted with the original {} content.
    """
    from zipfile import ZipFile

    from ci.ci_tools.storage.artifact_download import unpack

    archive = tmp_path / "report.zip"
    with ZipFile(archive, "w") as file:
        file.writestr("job.json", "{}")
        file.writestr("manifest.json", "{}")
    output = tmp_path / "report"
    unpack(archive, output, "report")
    assert (output / "job.json").read_text() == "{}"


def test_diagnostics_keep_original_paths(tmp_path):
    """hosted-publication-01: Native diagnostic paths remain directly readable.

    Scenario:
    - Create diagnostics.zip containing logs/woodpecker.log=failed and tests/result.xml.
    - Unpack the diagnostics group.
    - Expect the log contents and XML file at their original relative paths.
    """
    archive = tmp_path / "diagnostics.zip"
    with ZipFile(archive, "w") as file:
        file.writestr("logs/woodpecker.log", "failed")
        file.writestr("tests/result.xml", "<testsuites/>")
    adapter.unpack(archive, tmp_path / "output", "diagnostics")
    assert (tmp_path / "output/logs/woodpecker.log").read_text() == "failed"
    assert (tmp_path / "output/tests/result.xml").is_file()
