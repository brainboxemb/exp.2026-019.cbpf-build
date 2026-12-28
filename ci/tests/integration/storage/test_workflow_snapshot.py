"""
---
kind: tests
component: workflow-snapshot
purpose: Retain independent workflow outputs and refuse inconsistent recovery attempts.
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


def test_workflow_output_is_independent(remote, tmp_path):
    """sys06-13, hosted-publication-01, hosted-publication-08, sys06-02, sys06-03, sys06-04, sys06-14, sys06-18: Preserve unexecuted workflow output and exact attempt evidence."""
    from ci.ci_tools.storage.manifest import write_manifest

    def store(number, names, results, files, *, revision="a", attempt=1, parameters=None):
        source = tmp_path / f"workflow-{number}-{attempt}-{names[0]}"
        source.mkdir(exist_ok=True)
        for name, value in files.items():
            output = source / name
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(value)
        build = {
            "engine": "woodpecker",
            "schema_version": 1,
            "workflows": names,
            "workflow_results": results,
            "parameters": parameters or {},
            "passed": all(item["exit_code"] == 0 for item in results.values()),
        }
        (source / "job.json").write_text(json.dumps(build))
        write_manifest(source)
        record = {
            "repository": "owner/repo",
            "target": "build/dev",
            "run_number": number,
            "attempt": attempt,
            "run_id": 100 + number,
            "head_sha": revision * 40,
            "conclusion": "success" if build["passed"] else "failure",
            "output_evidence": "verified",
            "build_evidence": "verified",
            "build": build,
        }
        return update_snapshot(str(remote), "build/dev", BuildSnapshot(source, record).apply)

    def read(name):
        return git(remote, "show", "build/dev:" + name)

    def workflow(name):
        return json.loads(read(f"output/{name}/record.json"))

    pytest_result = {"exit_code": 0, "paths": ["tests/ci-unit.xml"]}
    docs_result = {"exit_code": 0, "paths": ["documentation"]}
    context_result = {"exit_code": 0, "paths": ["context"]}
    store(
        1,
        ["ci-pytest", "docs"],
        {"ci-pytest": pytest_result, "docs": docs_result},
        {"tests/ci-unit.xml": "all tests", "documentation/index.html": "site"},
    )
    docs = workflow("docs")
    assert read("output/docs/documentation/index.html") == "site"
    assert (
        "documentation/index.html"
        not in git(remote, "ls-tree", "-r", "--name-only", "build/dev").splitlines()
    )
    store(
        3,
        ["ci-pytest", "docs"],
        {"ci-pytest": {**pytest_result, "exit_code": 1}},
        {"tests/ci-unit.xml": "one failed test"},
        revision="b",
        parameters={"PYTEST_SELECTION": "ci/tests/test_one.py::test_case"},
    )
    assert workflow("docs") == docs
    assert read("output/docs/documentation/index.html") == "site"
    result = workflow("ci-pytest")
    assert result["result"] == "failure"
    assert result["head_sha"] == "b" * 40
    assert result["parameters"] == {"PYTEST_SELECTION": "ci/tests/test_one.py::test_case"}
    assert read("output/ci-pytest/tests/ci-unit.xml") == "one failed test"
    latest = read("record.json")
    assert json.loads(latest)["run_id"] == 103
    # Recovery of an older, different workflow leaves latest job evidence unchanged.
    store(2, ["context"], {"context": context_result}, {"context/index.yml": "index"}, revision="b")
    assert workflow("context")["run_id"] == 102
    assert read("record.json") == latest
    before = git(remote, "rev-parse", "build/dev")
    with pytest.raises(ValueError, match="newer workflow output"):
        store(
            2,
            ["ci-pytest"],
            {"ci-pytest": pytest_result},
            {"tests/ci-unit.xml": "old"},
            revision="b",
        )
    assert git(remote, "rev-parse", "build/dev") == before
    # A repeated recovery must not change the original files or parameters.
    for files, parameters in (
        (
            {"tests/ci-unit.xml": "different file"},
            {"PYTEST_SELECTION": "ci/tests/test_one.py::test_case"},
        ),
        ({"tests/ci-unit.xml": "one failed test"}, {"PYTEST_SELECTION": "ci/tests"}),
    ):
        with pytest.raises(ValueError, match="Workflow attempt evidence mismatch"):
            store(
                3,
                ["ci-pytest", "docs"],
                {"ci-pytest": {**pytest_result, "exit_code": 1}},
                files,
                revision="b",
                parameters=parameters,
            )
        assert git(remote, "rev-parse", "build/dev") == before
        assert read("output/ci-pytest/tests/ci-unit.xml") == "one failed test"
        assert workflow("ci-pytest") == result
    # Even if the first workflow can be recovered, a conflict in the second
    # workflow must prevent the entire snapshot from being written.
    with pytest.raises(ValueError, match="newer workflow output"):
        store(
            2,
            ["ci-behave", "ci-pytest"],
            {
                "ci-behave": {"exit_code": 0, "paths": ["tests/behave"]},
                "ci-pytest": pytest_result,
            },
            {"tests/behave/example.xml": "new", "tests/ci-unit.xml": "old"},
            revision="b",
        )
    assert git(remote, "rev-parse", "build/dev") == before
    # A failed workflow without a report replaces only its own earlier output.
    store(4, ["ci-pytest"], {"ci-pytest": {"exit_code": 7, "paths": ["tests/ci-unit.xml"]}}, {})
    assert workflow("ci-pytest")["files"] == {}
    assert workflow("ci-pytest")["exit_code"] == 7
    assert workflow("docs") == docs
    assert workflow("context")["run_id"] == 102
    assert git(remote, "rev-list", "--count", "build/dev") == "1"


def test_migrate_available_legacy_workflow_output(remote, tmp_path):
    """Preserve available old files without inventing their individual outcome."""
    from ci.ci_tools.storage.manifest import write_manifest

    source = tmp_path / "legacy"
    (source / "documentation").mkdir(parents=True)
    (source / "documentation/index.html").write_text("legacy site")
    build = {"workflows": ["docs"], "parameters": {}, "passed": True}
    (source / "job.json").write_text(json.dumps(build))
    write_manifest(source)
    record = {
        "repository": "owner/repo",
        "target": "build/dev",
        "run_number": 1,
        "attempt": 1,
        "run_id": 41,
        "head_sha": "a" * 40,
        "conclusion": "success",
        "output_evidence": "verified",
        "build": {"workflows": ["docs"]},
    }
    update_snapshot(str(remote), "build/dev", BuildSnapshot(source, record).apply)
    newer = tmp_path / "new"
    newer.mkdir()
    new_build = {
        "workflows": ["ci-lint"],
        "workflow_results": {"ci-lint": {"exit_code": 0, "paths": []}},
        "parameters": {},
        "passed": True,
    }
    (newer / "job.json").write_text(json.dumps(new_build))
    write_manifest(newer)
    current = {**record, "run_number": 2, "run_id": 42, "build": new_build}
    update_snapshot(str(remote), "build/dev", BuildSnapshot(newer, current).apply)
    old = json.loads(git(remote, "show", "build/dev:output/docs/record.json"))
    assert old["result"] == "unavailable"
    assert old["run_id"] == 41
    assert old["parameters"] == {}
    assert git(remote, "show", "build/dev:output/docs/documentation/index.html") == "legacy site"
    # Missing output from a later attempt does not erase the verified independent files.
    incomplete = {**current, "run_number": 3, "run_id": 43, "output_evidence": "partial"}
    update_snapshot(str(remote), "build/dev", BuildSnapshot(newer, incomplete).apply)
    assert json.loads(git(remote, "show", "build/dev:output/ci-lint/record.json"))["run_id"] == 42
    assert git(remote, "show", "build/dev:output/docs/documentation/index.html") == "legacy site"
