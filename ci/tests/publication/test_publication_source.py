"""
---
kind: tests
component: publication-source
purpose: "Verify native identity and freshness before and after selective preparation."
tests:
  - ci/ci_tools/publication/pages/source.py
context:
  architecture: ci/docs/architecture/publication.md
---
"""

# Simulate native run, branch and PR information returned by GitHub.
# Check that publication uses the selected current producer and downloads only
# the required artifact groups. Refuse stale or changed sources before staging.

import pytest

from ci.ci_tools.publication.pages import source as adapter
from ci.ci_tools.publication.pages.policy import Publication

REPO = "owner/repo"
REV = "a" * 40
HEAD = "b" * 40


def producer(**overrides):
    return {
        "id": 42,
        "run_attempt": 1,
        "run_number": 12,
        "status": "completed",
        "conclusion": "success",
        "path": ".github/workflows/ci.yml",
        "repository": {"full_name": REPO},
        "head_repository": {"full_name": REPO},
        "head_branch": "dev",
        "head_sha": REV,
        "event": "push",
        **overrides,
    }


def pr(**overrides):
    return {
        "number": 2,
        "state": "open",
        "base": {"ref": "dev", "repo": {"full_name": REPO}},
        "head": {"repo": {"full_name": REPO}, "sha": HEAD},
        "merge_commit_sha": REV,
        **overrides,
    }


def responses(monkeypatch, *items):
    sequence = iter(items)
    monkeypatch.setattr(adapter, "gh_json", lambda *args: next(sequence))


def test_permanent_source(monkeypatch):
    """Accept current integrated source evidence for the requested environment.

    Scenario:
    - Mock successful DEV run 42 attempt 1 for REV and current DEV ref at the same SHA.
    - Verify source for a full DEV publication.
    - Expect revision REV and native run number 12.
    """
    responses(monkeypatch, producer(), {"object": {"sha": REV}})
    assert adapter.verify_source(REPO, 42, 1, Publication("dev", "full")) == (REV, 12)


@pytest.mark.parametrize(
    "changes",
    [
        {"run_attempt": 2},
        {"conclusion": "failure"},
        {"status": "in_progress"},
        {"path": ".github/workflows/other.yml"},
        {"head_repository": {"full_name": "other/repo"}},
        {"head_branch": "main"},
    ],
)
def test_invalid_producer(monkeypatch, changes):
    """Refuse invalid or mismatched native publication producers.

    Scenario:
    - Mock the DEV producer with wrong attempt, failure, in-progress state, wrong workflow file,
      foreign head repository or MAIN branch.
    - Verify source for run 42 attempt 1, DEV full.
    - Expect ValueError for each mismatch.
    """
    responses(monkeypatch, producer(**changes), {"jobs": [], "total_count": 0})
    with pytest.raises(ValueError):
        adapter.verify_source(REPO, 42, 1, Publication("dev", "full"))


def test_stale_permanent_source(monkeypatch):
    """Reject publication from an integrated commit that is no longer current.

    Scenario:
    - Mock a successful DEV run for REV but the current DEV ref at HEAD.
    - Verify source for full DEV publication.
    - Expect ValueError identifying stale source.
    """
    responses(monkeypatch, producer(), {"object": {"sha": HEAD}})
    with pytest.raises(ValueError, match="stale"):
        adapter.verify_source(REPO, 42, 1, Publication("dev", "full"))


def test_test_candidate_identity(monkeypatch):
    """Resolve the exact source identity of the requested PR publication.

    Scenario:
    - Mock PR run 42 with head HEAD and PR 2, and current open PR with merge commit REV.
    - Verify a TEST report for PR 2.
    - Expect the actual merge commit REV and run number 12.
    """
    responses(
        monkeypatch,
        producer(event="pull_request", head_sha=HEAD, pull_requests=[{"number": 2}]),
        pr(),
    )
    assert adapter.verify_source(REPO, 42, 1, Publication("test", "report", 2)) == (REV, 12)


@pytest.mark.parametrize(
    "changes",
    [
        {"state": "closed"},
        {"head": {"repo": {"full_name": REPO}, "sha": REV}},
        {"head": {"repo": {"full_name": "other/repo"}, "sha": HEAD}},
    ],
)
def test_stale_or_invalid_pr(monkeypatch, changes):
    """Reject stale or invalid PR publication candidates.

    Scenario:
    - Mock successful PR 2 run for HEAD; change current PR to closed, another head SHA or foreign
      repository.
    - Verify its TEST report publication.
    - Expect ValueError.
    """
    responses(
        monkeypatch,
        producer(event="pull_request", head_sha=HEAD, pull_requests=[{"number": 2}]),
        pr(**changes),
    )
    with pytest.raises(ValueError):
        adapter.verify_source(REPO, 42, 1, Publication("test", "report", 2))


@pytest.mark.parametrize(
    "profile,expected",
    [
        ("report", ["report"]),
        ("documentation", ["report", "documentation"]),
        ("full", ["report", "documentation", "products"]),
    ],
)
@pytest.mark.parametrize("stale", [False, True])
def test_preparation_downloads_only_selected(monkeypatch, tmp_path, profile, expected, stale):
    """Download only requested publication groups and refuse a source that changes during preparation.

    Scenario:
    - Mock source verification twice, with the same revision or a changed revision on the second
      read. Select report, documentation or full.
    - Prepare publication with substitute download and staging functions recording requested
      groups.
    - Expect only the profile groups downloaded. If unchanged, expect the staged index and artifact
      count; if changed, expect ValueError and no output directory.
    """
    revisions = iter([(REV, 12), (HEAD if stale else REV, 12)])
    monkeypatch.setattr(adapter, "verify_source", lambda *args, **kwargs: next(revisions))
    groups = []

    def download(repo, run, attempt, group, destination):
        groups.append(group)
        return {"name": group, "downloaded_bytes": 10}

    def stage(source, destination, request, **kwargs):
        destination.mkdir()
        (destination / "index.html").write_text("staged")
        return {"revision": kwargs["revision"]}

    monkeypatch.setattr(adapter, "download_group", download)
    monkeypatch.setattr(adapter, "stage_publication", stage)
    output = tmp_path / "output"
    request = Publication("test", profile, 2)
    if stale:
        with pytest.raises(ValueError, match="changed"):
            adapter.prepare_publication(REPO, 42, 1, request, output)
        assert not output.exists()
    else:
        result = adapter.prepare_publication(REPO, 42, 1, request, output)
        assert len(result["artifacts"]) == len(expected)
        assert (output / "index.html").read_text() == "staged"
    assert groups == expected


def test_checked_pages_candidates_keep_separate_sources(monkeypatch, tmp_path):
    """A checked candidate cannot reuse the source revision of a different run.

    Scenario:
    - Create two checked DEV candidates for run 42/REV/12 and run 43/HEAD/13 with mocked source
      reads.
    - Check both stored identities, then reverify against HEAD.
    - Expect the first candidate to reject the changed revision and the second to verify
      successfully.
    """
    request = Publication("dev", "full")
    revisions = iter([(REV, 12), (HEAD, 13), (HEAD, 13), (HEAD, 13)])
    monkeypatch.setattr(adapter, "verify_source", lambda *args, **kwargs: next(revisions))
    first = adapter.PagesCandidate.read(REPO, 42, 1, request, tmp_path / "first")
    second = adapter.PagesCandidate.read(REPO, 43, 1, request, tmp_path / "second")
    assert (first.run, first.revision, first.run_number) == (42, REV, 12)
    assert (second.run, second.revision, second.run_number) == (43, HEAD, 13)
    with pytest.raises(ValueError, match="changed"):
        first.verify()
    second.verify()
