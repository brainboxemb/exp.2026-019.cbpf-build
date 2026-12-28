"""
---
kind: tests
component: context
purpose: Compare real checkout navigation to authored source.
tests:
  - ci/ci_tools/documentation/context.py
  - ci/ci_tools/documentation/context_sources.py
context:
  architecture: ci/docs/architecture/publication.md
  requirements: ci/docs/design/context.yml
---
"""

import json
import subprocess
from pathlib import Path

import pytest
import yaml

from ci.tests.support.context_files import read, section


@pytest.fixture(scope="module")
def repository_context():
    """Generate the real checkout index once for the read-only navigation checks."""
    root = Path(__file__).resolve().parents[4]
    result = subprocess.run(
        ["python", "-m", "ci", "context", "--root", str(root)],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
    )
    return root, json.loads(result.stdout)


def test_current_repository_context(repository_context):
    """Generate an index of the actual checkout and expose a source module and revision."""
    root, measured = repository_context
    manifest = read(root, "_manifest.yml")
    assert manifest["source_revision"]
    assert any(
        item["source"] == "ci/ci_tools/documentation/context.py" and item["symbols"]
        for item in section(root, "modules", "ci-tools")["context"]
    )
    print("CONTEXT_MEASUREMENT " + json.dumps(measured))


def test_current_use_case_navigation(repository_context):
    """context-02: Index every authored case and its exact system requirement links."""
    root, _ = repository_context
    docs = root / "ci/docs"
    expected = {}
    for path in sorted((docs / "use-cases").glob("*.yml")):
        authored = yaml.safe_load(path.read_text(encoding="utf-8"))
        expected[path.stem] = {
            "source": path.relative_to(root).as_posix(),
            "cases": [(case["id"], case["title"]) for case in authored["use_cases"]],
        }

    parents = {identity: [] for group in expected.values() for identity, _ in group["cases"]}
    for path in sorted((docs / "requirements").glob("sys*.yml")):
        authored = yaml.safe_load(path.read_text(encoding="utf-8"))
        for requirement in authored["requirements"]:
            parent = requirement.get("parent", [])
            for identity in [parent] if isinstance(parent, str) else parent:
                parents[identity].append(requirement["id"])

    cases = section(root, "use-cases", "ci-tools")
    assert set(cases) == set(expected)
    for name, group in expected.items():
        actual = cases[name]
        assert actual["source"] == group["source"]
        assert [(case["id"], case["title"]) for case in actual["use_cases"]] == group["cases"]
        for case in actual["use_cases"]:
            assert case["system_requirements"] == sorted(parents[case["id"]])
