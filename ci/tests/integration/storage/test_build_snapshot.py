"""
---
kind: tests
component: build-snapshot
purpose: Replace retained build files and rotate logs without changing independent refs.
tests:
  - ci/ci_tools/storage/snapshot/build.py
  - ci/ci_tools/storage/snapshot/git.py
context:
  architecture: ci/docs/architecture/publication.md
---
"""

import json

import pytest

from ci.ci_tools.storage.snapshot.build import BuildSnapshot
from ci.ci_tools.storage.snapshot.git import update_snapshot
from ci.tests.support.local_git import git


def test_build_output_replaces_everything_without_history(remote, tmp_path):
    """Legacy attempts without workflow evidence retain their original flat storage behavior."""
    src = tmp_path / "source"
    src.mkdir()
    (src / "old.txt").write_text("old")
    record = {
        "repository": "owner/repo",
        "target": "build/dev",
        "run_number": 2,
        "attempt": 1,
        "run_id": 42,
        "head_sha": "a" * 40,
        "conclusion": "success",
        "output_evidence": "verified",
    }
    first = update_snapshot(str(remote), "build/dev", BuildSnapshot(src, record).apply)
    other = {**record, "target": "build/main"}
    other_sha = update_snapshot(str(remote), "build/main", BuildSnapshot(src, other).apply)
    (src / "old.txt").unlink()
    (src / "failure.log").write_text("failed")
    newer = {**record, "run_number": 3, "run_id": 43, "conclusion": "failure"}
    second = update_snapshot(str(remote), "build/dev", BuildSnapshot(src, newer).apply)
    assert first != second
    assert git(remote, "rev-list", "--count", "build/dev") == "1"
    assert git(remote, "ls-tree", "-r", "--name-only", "build/dev").splitlines() == [
        "failure.log",
        "record.json",
    ]
    assert git(remote, "rev-parse", "build/main") == other_sha
    with pytest.raises(ValueError, match="newer"):
        update_snapshot(str(remote), "build/dev", BuildSnapshot(src, record).apply)
    assert git(remote, "rev-parse", "build/dev") == second
    assert update_snapshot(str(remote), "build/dev", BuildSnapshot(src, newer).apply) == second


def test_incomplete_recovery_does_not_erase_verified_snapshot(remote, tmp_path):
    """hosted-publication-04: Missing artifacts cannot erase the same verified attempt."""
    src = tmp_path / "source"
    src.mkdir()
    record = {
        "repository": "owner/repo",
        "target": "build/dev",
        "run_number": 2,
        "attempt": 1,
        "run_id": 42,
        "head_sha": "a" * 40,
        "conclusion": "success",
        "output_evidence": "verified",
    }
    (src / "job.json").write_text("{}")
    first = update_snapshot(str(remote), "build/dev", BuildSnapshot(src, record).apply)
    with pytest.raises(ValueError, match="erase"):
        update_snapshot(
            str(remote),
            "build/dev",
            BuildSnapshot(src, {**record, "output_evidence": "unavailable"}).apply,
        )
    assert git(remote, "rev-parse", "build/dev") == first


def test_build_log_rotation_and_original_identity(remote, tmp_path):
    """sys06-16, hosted-publication-07, sys06-15, sys06-17, sys06-20: Store at most ten combined logs per branch, including failed attempts."""
    source = tmp_path / "source"
    (source / "logs").mkdir(parents=True)
    record = {
        "repository": "owner/repo",
        "target": "build/dev",
        "run_number": 1,
        "attempt": 1,
        "run_id": 41,
        "head_sha": "a" * 40,
        "conclusion": "success",
        "output_evidence": "verified",
    }

    # Start with a snapshot produced by the previous storage implementation.
    def legacy(root):
        (root / "logs").mkdir()
        (root / "logs/woodpecker.log").write_text("legacy")
        (root / "record.json").write_text(json.dumps(record))

    update_snapshot(str(remote), "build/dev", legacy)
    other = {**record, "target": "build/main"}
    (source / "logs/woodpecker.log").write_text("MAIN")
    main = update_snapshot(str(remote), "build/main", BuildSnapshot(source, other).apply)

    def store(number, attempt=1, *, has_log=True):
        current = {
            **record,
            "run_number": number,
            "run_id": 40 + number,
            "attempt": attempt,
            "head_sha": "b" * 40,
            "conclusion": "failure" if number % 2 else "success",
        }
        log = source / "logs/woodpecker.log"
        if has_log:
            log.write_text(f"log {number}/{attempt}")
        else:
            log.unlink(missing_ok=True)
        return update_snapshot(str(remote), "build/dev", BuildSnapshot(source, current).apply)

    def logs():
        return [
            name
            for name in git(remote, "ls-tree", "-r", "--name-only", "build/dev").splitlines()
            if name.endswith(".log")
        ]

    store(2)
    assert "legacy" in git(remote, "show", "build/dev:logs/build/1-1-41.log")
    for number in range(3, 13):
        store(number)
        assert len(logs()) == min(number, 10)
    assert "logs/build/2-1-42.log" not in logs()
    assert "logs/build/3-1-43.log" in logs()
    newest = store(12, 2)
    assert len(logs()) == 10
    assert "logs/build/3-1-43.log" not in logs()
    assert "logs/build/12-2-52.log" in logs()
    assert store(12, 2) == newest
    log = git(remote, "show", "build/dev:logs/build/12-2-52.log")
    assert "Run: 52" in log and "Attempt: 2" in log and "Source: " + "b" * 40 in log
    assert log.endswith("log 12/2")
    current = json.loads(git(remote, "show", "build/dev:record.json"))
    (source / "logs/woodpecker.log").write_text("different content")
    with pytest.raises(ValueError, match="Build log content mismatch"):
        update_snapshot(str(remote), "build/dev", BuildSnapshot(source, current).apply)
    assert git(remote, "rev-parse", "build/dev") == newest
    assert git(remote, "show", "build/dev:logs/build/12-2-52.log") == log
    assert current["build_log"] == "logs/build/12-2-52.log"
    before = logs()
    store(13, has_log=False)
    assert logs() == before
    assert git(remote, "rev-list", "--count", "build/dev") == "1"
    assert git(remote, "rev-parse", "build/main") == main
