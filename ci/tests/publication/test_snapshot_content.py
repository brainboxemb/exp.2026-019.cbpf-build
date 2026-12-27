"""
---
kind: tests
component: snapshot-content
purpose: "Exercise partial updates and bounded run history with actual Git snapshots."
tests:
  - ci/ci_tools/storage/snapshot/build.py
  - ci/ci_tools/storage/snapshot/context.py
  - ci/ci_tools/publication/pages/snapshot.py
context:
  architecture: ci/docs/architecture/publication.md
---
"""

# Store successive build, context and Pages fixtures in temporary Git repositories.
# Compare actual retained paths, refs, logs and per-workflow records after each update.
# Check that failed or older attempts cannot erase newer verified output.

import json
import subprocess

import pytest

from ci.ci_tools.publication.pages.policy import Publication
from ci.ci_tools.publication.pages.snapshot import apply_pages, remove_preview
from ci.ci_tools.storage.artifacts import fingerprint
from ci.ci_tools.storage.snapshot.build import BuildSnapshot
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


def staged(root, request, number=1, attempt=1):
    root.mkdir()
    names = ["index.html", "tests/index.html", "reports/index.html"]
    content = []
    if "documentation" in request.groups:
        content.append("documentation/index.html")
    if "products" in request.groups:
        content += ["downloads/ci/ci.whl", "downloads/library/lib.whl"]
    for name in names + content:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"{request.directory} {number} {attempt}")
    manifest = {
        "schema_version": 1,
        "environment": request.environment,
        "profile": request.profile,
        "pr": request.pr,
        "run_number": number,
        "attempt": attempt,
        "run_id": number,
        "files": {name: fingerprint(root / name) for name in content},
    }
    (root / "manifest.json").write_text(json.dumps(manifest))
    return root


def test_independent_pages_and_preview_cleanup(remote, tmp_path):
    """Remove a selected PR preview without deleting other published environments.

    Scenario:
    - Publish MAIN and DEV full output, TEST PR 1 report, and TEST PR 2 documentation into a real
      temporary gh-pages ref.
    - Remove only preview PR 1.
    - Expect MAIN HTML, DEV wheel and PR 2 documentation preserved, PR 1 files and index entry
      gone, and one commit in gh-pages history.
    """
    for i, request in enumerate(
        (
            Publication("main", "full"),
            Publication("dev", "full"),
            Publication("test", "report", 1),
            Publication("test", "documentation", 2),
        )
    ):
        source = staged(tmp_path / f"stage-{i}", request)
        update_snapshot(
            str(remote),
            "gh-pages",
            lambda root, source=source, request=request: apply_pages(root, source, request),
        )
    update_snapshot(str(remote), "gh-pages", lambda root: remove_preview(root, 1))
    listing = git(remote, "ls-tree", "-r", "--name-only", "gh-pages")
    assert "main/documentation/index.html" in listing
    assert "dev/downloads/ci/ci.whl" in listing
    assert "test/pr-2/documentation/index.html" in listing
    assert "test/pr-1/" not in listing
    assert "test/pr-1" not in git(remote, "show", "gh-pages:index.html")
    assert git(remote, "rev-list", "--count", "gh-pages") == "1"


def test_build_output_replaces_everything_without_history(remote, tmp_path):
    """Legacy attempts without workflow evidence retain their original flat storage behavior.

    Scenario:
    - Store a legacy flat build/dev snapshot with old.txt and separately store build/main. Replace
      DEV with a newer failed run containing failure.log.
    - Expect a new single-commit DEV ref containing only failure.log and record.json, with MAIN
      unchanged.
    - Attempt an older replacement and expect ValueError; repeating the identical current snapshot
      must return the same SHA.
    """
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
    """hosted-publication-04: Missing artifacts cannot erase the same verified attempt.

    Scenario:
    - Store verified build/dev output for run 42 attempt 1 in a temporary Git remote.
    - Recover that same attempt with output_evidence=unavailable.
    - Expect ValueError about erasing verified output and the original ref unchanged.
    """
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


def test_older_page_attempt_cannot_replace_newer_attempt(remote, tmp_path):
    """Reject older Pages output without modifying the current published ref.

    Scenario:
    - Publish TEST PR 1 report for run number 2 attempt 2.
    - Try publishing attempt 1 of the same run.
    - Expect ValueError about newer output and the original gh-pages SHA unchanged.
    """
    request = Publication("test", "report", 1)
    newer = staged(tmp_path / "new", request, number=2, attempt=2)
    first = update_snapshot(str(remote), "gh-pages", lambda root: apply_pages(root, newer, request))
    older = staged(tmp_path / "old", request, number=2, attempt=1)
    with pytest.raises(ValueError, match="newer"):
        update_snapshot(str(remote), "gh-pages", lambda root: apply_pages(root, older, request))
    assert git(remote, "rev-parse", "gh-pages") == first


def test_context_readme_publication(tmp_path):
    """The publisher accepts the generator's root README, but not arbitrary files.

    Scenario:
    - Create a valid legacy context manifest/catalog and README.md, with matching producer metadata
      and file fingerprints.
    - Apply context to a temporary output; expect the README contents.
    - Add unexpected.txt, regenerate the manifest and apply again. Expect ValueError and the
      original README to remain.
    """
    import yaml

    from ci.ci_tools.storage.snapshot.context import apply_context

    source = tmp_path / "source"
    context = source / "context"
    context.mkdir(parents=True)
    metadata = {
        "repository": "owner/repo",
        "revision": "abc",
        "source_state": "clean",
        "run_id": "1",
        "run_attempt": "1",
        "ref": "refs/heads/dev",
        "event": "push",
    }
    (source / "run.json").write_text(json.dumps({"metadata": metadata, "passed": True}))
    (context / "manifest.yml").write_text(
        yaml.safe_dump(
            {
                "generator": "ci-context",
                "schema_version": 1,
                "source_revision": "abc",
                "source_state": "clean",
                "entry": "catalog.yml",
            }
        )
    )
    (context / "catalog.yml").write_text("entries: []")
    (context / "README.md").write_text("# Navigation")

    def inventory():
        (source / "manifest.json").write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "producer": metadata,
                    "passed": True,
                    "files": {"run.json": fingerprint(source / "run.json")},
                    "context_files": {
                        p.relative_to(source).as_posix(): fingerprint(p) for p in context.iterdir()
                    },
                }
            )
        )

    inventory()
    root = tmp_path / "published"
    root.mkdir()
    args = dict(
        repository="owner/repo", branch="dev", revision="abc", run=1, attempt=1, run_number=1
    )
    apply_context(root, source, **args)
    assert (root / "README.md").read_text() == "# Navigation"
    (context / "unexpected.txt").write_text("not allowed")
    inventory()
    with pytest.raises(ValueError, match="Unexpected context file"):
        apply_context(root, source, **args)
    assert (root / "README.md").read_text() == "# Navigation"


@pytest.mark.parametrize("schema", [2, 3])
def test_functional_context_replaces_previous_layout(tmp_path, schema):
    """context-03: Publish a functional schema, replace old output, and refuse legacy paths.

    Scenario:
    - Create schema 2 or 3 functional context files, including ci/modules/job.yml; prepare an
      existing schema 1 publication with tree/old.yml.
    - Apply verified run 2 context and expect the old tree removed, job.yml copied and correct
      schema version.
    - Add a legacy tree path to the source and recompute its manifest. Expect refusal and the
      previously published job.yml unchanged.
    """
    import yaml

    from ci.ci_tools.storage.manifest import write_manifest
    from ci.ci_tools.storage.snapshot.context import apply_context

    manifest_name = "_manifest.yml" if schema == 3 else "manifest.yml"
    catalog_name = "_catalog.yml" if schema == 3 else "catalog.yml"
    source = tmp_path / "source"
    context = source / "context"
    (context / "ci/modules").mkdir(parents=True)
    metadata = {
        "repository": "owner/repo",
        "revision": "abc",
        "source_state": "clean",
        "run_id": "2",
        "run_attempt": "1",
        "ref": "refs/heads/dev",
        "event": "push",
    }
    (source / "run.json").write_text(json.dumps({"metadata": metadata, "passed": True}))
    (context / manifest_name).write_text(
        yaml.safe_dump(
            {
                "generator": "ci-context",
                "schema_version": schema,
                "source_revision": "abc",
                "source_state": "clean",
                "entry": catalog_name,
            }
        )
    )
    (context / catalog_name).write_text("products: []")
    (context / "ci" / catalog_name).write_text("product: ci")
    (context / "ci/modules/job.yml").write_text("component: job")
    root = tmp_path / "published"
    (root / "tree").mkdir(parents=True)
    (root / "tree/old.yml").write_text("old")
    (root / "manifest.yml").write_text(
        yaml.safe_dump(
            {
                "generator": "ci-context",
                "schema_version": 1,
                "publication": {"branch": "dev", "run_number": 1, "attempt": 1},
            }
        )
    )
    args = dict(
        repository="owner/repo", branch="dev", revision="abc", run=2, attempt=1, run_number=2
    )
    write_manifest(source)
    apply_context(root, source, **args)
    assert not (root / "tree").exists()
    assert (root / "ci/modules/job.yml").read_text() == "component: job"
    assert yaml.safe_load((root / manifest_name).read_text())["schema_version"] == schema

    (context / "tree").mkdir()
    (context / "tree/old.yml").write_text("not allowed in schema 2")
    write_manifest(source)
    with pytest.raises(ValueError, match="Unexpected context file"):
        apply_context(root, source, **args)
    assert (root / "ci/modules/job.yml").read_text() == "component: job"


@pytest.mark.parametrize("schema", [4, 5])
def test_flat_context_snapshot_requires_exact_inventory(tmp_path, schema):
    """context-03: Publish only the flat navigation files of the declared schema.

    Scenario:
    - Create verified flat context schema 4 or 5 with its exact required YAML files.
    - Apply to output; expect exactly the declared files and schema version.
    - Try a floating-point schema version, an extra YAML file, then a missing tests.yml. Expect
      each rejected; previously published manifest and tests.yml remain, and extra.yml is absent.
    """
    import yaml

    from ci.ci_tools.storage.manifest import write_manifest
    from ci.ci_tools.storage.snapshot.context import apply_context

    source = tmp_path / "source"
    context = source / "context"
    context.mkdir(parents=True)
    metadata = {
        "repository": "owner/repo",
        "revision": "abc",
        "source_state": "clean",
        "run_id": "2",
        "run_attempt": "1",
        "ref": "refs/heads/dev",
        "event": "push",
    }
    (source / "run.json").write_text(json.dumps({"metadata": metadata, "passed": True}))
    (context / "_manifest.yml").write_text(
        yaml.safe_dump(
            {
                "generator": "ci-context",
                "schema_version": schema,
                "source_revision": "abc",
                "source_state": "clean",
                "entry": "_catalog.yml",
            }
        )
    )
    for name in ("_catalog", "use-cases", "requirements", "architecture", "modules", "tests"):
        (context / (name + ".yml")).write_text("products: {}")
    if schema == 5:
        (context / "module_requirements.yml").write_text("products: {}")
    root = tmp_path / "published"
    root.mkdir()
    args = dict(
        repository="owner/repo", branch="dev", revision="abc", run=2, attempt=1, run_number=2
    )
    write_manifest(source)
    apply_context(root, source, **args)
    expected = {
        "_catalog.yml",
        "_manifest.yml",
        "architecture.yml",
        "modules.yml",
        "requirements.yml",
        "tests.yml",
        "use-cases.yml",
    }
    if schema == 5:
        expected.add("module_requirements.yml")
    assert {p.name for p in root.iterdir()} == expected
    assert yaml.safe_load((root / "_manifest.yml").read_text())["schema_version"] == schema
    # YAML floats compare equal to integers in Python, but are not schema versions.
    manifest_path = context / "_manifest.yml"
    original = manifest_path.read_text()
    malformed = yaml.safe_load(original)
    malformed["schema_version"] = float(schema)
    manifest_path.write_text(yaml.safe_dump(malformed))
    write_manifest(source)
    with pytest.raises(ValueError, match="Context source identity mismatch"):
        apply_context(root, source, **args)
    assert yaml.safe_load((root / "_manifest.yml").read_text())["schema_version"] == schema
    manifest_path.write_text(original)
    (context / "extra.yml").write_text("unwanted: true")
    write_manifest(source)
    with pytest.raises(ValueError, match="context inventory"):
        apply_context(root, source, **args)
    assert not (root / "extra.yml").exists()
    (context / "extra.yml").unlink()
    (context / "tests.yml").unlink()
    write_manifest(source)
    with pytest.raises(ValueError, match="context inventory"):
        apply_context(root, source, **args)
    assert (root / "tests.yml").exists()


def test_build_log_rotation_and_original_identity(remote, tmp_path):
    """sys06-16, hosted-publication-07, sys06-15, sys06-17, sys06-20: Store at most ten combined logs per branch, including failed attempts.

    Scenario:
    - Seed build/dev with a legacy log for run 41 and build/main with its own log. Store DEV runs 2
      through 12, alternating success/failure, then retry run 12.
    - Expect old logs migrated, at most ten retained, oldest removed, exact retry filename,
      run/attempt/source header and content; identical retry is idempotent.
    - Try altered content for the same attempt and expect refusal without changing the ref/log.
      Store run 13 without a log; expect no rotation, one DEV commit and MAIN unchanged.
    """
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


def test_workflow_output_is_independent(remote, tmp_path):
    """sys06-13, hosted-publication-01, hosted-publication-08, sys06-02, sys06-03, sys06-04, sys06-14, sys06-18: Preserve unexecuted workflow output and exact attempt evidence.

    Scenario:
    - Store DEV run 1 with pytest and docs output; run 3 fails a selected pytest case without
      executing docs, at a different source SHA.
    - Expect docs preserved and pytest files/record replaced with failed outcome, exact selector
      and SHA. Recover older run 2 context without changing latest record.
    - Try recovering older pytest, changing same-attempt bytes/parameters, or mixing recoverable
      Behave with a stale pytest result; expect each rejected atomically. Store run 4 failed pytest
      without a report; expect only its previous files cleared, docs/context preserved and one
      commit.
    """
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
    """Preserve available old files without inventing their individual outcome.

    Scenario:
    - Store legacy DEV docs output without individual workflow result metadata, then a newer
      successful ci-lint workflow.
    - Expect the old docs file migrated under output/docs with original run ID and unavailable
      outcome.
    - Store a later partial attempt; expect verified ci-lint record and legacy HTML still present.
    """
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
