"""
---
kind: tests
component: snapshot
purpose: "Verify snapshot updates and leases against a real local bare Git remote."
tests:
  - ci/ci_tools/storage/snapshot/git.py
context:
  architecture: ci/docs/architecture/publication.md
---
"""

# Create real temporary Git repositories and update generated snapshot refs.
# Read the resulting commits and files to check history replacement, preservation
# of other paths and refusal of stale writes or changes to source branches.

import subprocess

import pytest

from ci.ci_tools.storage.snapshot.git import update_snapshot


def git(root, *args):
    return subprocess.check_output(
        ["git", *args], cwd=root, stderr=subprocess.PIPE, text=True
    ).strip()


@pytest.fixture
def remote(tmp_path):
    path = tmp_path / "remote.git"
    git(tmp_path, "init", "--bare", str(path))
    return path


def put(root, path, text):
    file = root / path
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(text, encoding="utf-8")


@pytest.mark.parametrize("branch", ["build/dev", "build/pr-42", "gh-pages"])
def test_snapshot_replaces_history_and_preserves_other_paths(remote, branch):
    """Update a generated ref with one parentless commit while preserving independent paths.

    Scenario:
    - Use a temporary bare Git remote and select build/dev, build/pr-42 or gh-pages.
    - Create a snapshot containing main/index.html and dev/old.txt; replace only dev/old.txt with
      dev/index.html.
    - Expect a different commit, exactly one commit in the new ref history and only the two
      expected HTML files with original main and new dev contents.
    """

    def initial(root):
        put(root, "main/index.html", "main")
        put(root, "dev/old.txt", "old")

    first = update_snapshot(str(remote), branch, initial)

    def change(root):
        (root / "dev/old.txt").unlink()
        put(root, "dev/index.html", "dev")

    second = update_snapshot(str(remote), branch, change)
    assert first != second
    assert git(remote, "rev-list", "--count", branch) == "1"
    assert git(remote, "show", f"{branch}:main/index.html") == "main"
    assert git(remote, "show", f"{branch}:dev/index.html") == "dev"
    assert git(remote, "ls-tree", "-r", "--name-only", branch).splitlines() == [
        "dev/index.html",
        "main/index.html",
    ]


@pytest.mark.parametrize("existing", [True, False])
def test_stale_writer_cannot_overwrite_new_snapshot(remote, existing):
    """Prevent an older writer from overwriting a concurrent ref update.

    Scenario:
    - Start with build/pr-42 either absent or containing value=initial.
    - During a snapshot update, publish a newer value=new, then attempt to publish the stale value.
    - Expect CalledProcessError from the stale write and value=new to remain on the remote ref.
    """
    if existing:
        update_snapshot(str(remote), "build/pr-42", lambda root: put(root, "value", "initial"))

    def stale(root):
        update_snapshot(str(remote), "build/pr-42", lambda other: put(other, "value", "new"))
        put(root, "value", "stale")

    with pytest.raises(subprocess.CalledProcessError):
        update_snapshot(str(remote), "build/pr-42", stale)
    assert git(remote, "show", "build/pr-42:value") == "new"


def test_failed_mutation_does_not_change_ref(remote):
    """Keep the existing ref unchanged when snapshot mutation fails.

    Scenario:
    - Publish gh-pages with index=old and remember its commit.
    - Attempt a replacement that writes index=broken and raises ValueError.
    - Expect the exception and the gh-pages commit to remain the original one.
    """
    first = update_snapshot(str(remote), "gh-pages", lambda root: put(root, "index", "old"))

    def fail(root):
        put(root, "index", "broken")
        raise ValueError("invalid output")

    with pytest.raises(ValueError):
        update_snapshot(str(remote), "gh-pages", fail)
    assert git(remote, "rev-parse", "gh-pages") == first


@pytest.mark.parametrize(
    "branch", ["main", "dev", "run", "build", "build123", "runs/42-1", "feature/test", "build/pr-0"]
)
def test_source_branches_cannot_be_updated(remote, branch):
    """Reject snapshot writes to source branches and unsupported refs.

    Scenario:
    - Use an empty bare Git remote and choose main, dev, legacy/unsupported build names, a topic
      branch or build/pr-0.
    - Attempt update_snapshot for that ref.
    - Expect ValueError and no branch refs to be created.
    """
    with pytest.raises(ValueError):
        update_snapshot(str(remote), branch, lambda root: None)
    assert git(remote, "for-each-ref", "refs/heads") == ""
