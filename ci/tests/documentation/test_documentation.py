"""Check that documentation lives with the code and follows the agreed layout.

---
kind: tests
component: documentation
purpose: "Check that documentation lives with the code and follows the agreed layout."
context:
  architecture: ci/docs/architecture.md
---
"""

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
CI = ROOT / "ci"
DOCS = CI / "docs"


def public_members(node):
    """Yield declared public classes, functions and class methods."""
    for child in node.body:
        if isinstance(child, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            if child.name.startswith("_"):
                continue
            yield child
            if isinstance(child, ast.ClassDef):
                yield from public_members(child)


def test_public_interfaces_have_source_docstrings():
    """Every public declaration in the two packages has its own description."""
    missing = []
    for package in (CI / "ci_tools", ROOT / "src"):
        for path in sorted(package.rglob("*.py")):
            module = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            if not ast.get_docstring(module):
                missing.append(f"{path.relative_to(ROOT)}: module")
            for node in public_members(module):
                if not ast.get_docstring(node):
                    missing.append(f"{path.relative_to(ROOT)}:{node.lineno}: {node.name}")
    assert not missing, "\n".join(missing)


def test_documentation_has_no_duplicate_inventories():
    """The source and tests own their API and case descriptions."""
    for name in (
        "history",
        "reference",
        "requirements.md",
        "verification.md",
        "storage.md",
        "architecture-status.md",
    ):
        assert not (DOCS / name).exists(), name
    assert (DOCS / "architecture/execution.md").is_file()
    assert (DOCS / "architecture/publication.md").is_file()
    assert (DOCS / "operations.md").is_file()


def test_markdown_has_header_and_title():
    """Each authored document has a short YAML header for navigation."""
    import yaml

    for folder in (DOCS, ROOT / "docs"):
        for path in folder.rglob("*.md"):
            content = path.read_text(encoding="utf-8")
            relative = str(path.relative_to(ROOT))
            assert content.startswith("---\n"), relative
            _, raw, body = content.split("---", 2)
            header = yaml.safe_load(raw)
            required = {"kind", "component", "purpose"}
            allowed = required.copy()
            if path.parent.name == "changes" and path.name.startswith("CR-"):
                required |= {"id", "title", "status"}
                allowed |= {"id", "title", "status", "requirements"}
            assert required <= set(header) <= allowed, relative
            assert all(isinstance(header[key], str) and header[key].strip() for key in required), (
                relative
            )
            assert body.lstrip().startswith("# "), relative


def test_claude_is_canonical():
    """Both agent entry points resolve to one skill procedure."""
    import yaml

    instructions = (ROOT / "CLAUDE.md").read_text(encoding="utf-8")
    assert "CLAUDE.md" in (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    for name in (
        "software-change",
        "write-requirements",
        "write-test",
        "skill-authoring",
        "write-architecture",
        "write-use-cases",
    ):
        canonical = f".claude/skills/{name}/SKILL.md"
        adapter = f".agents/skills/{name}/SKILL.md"
        main = (ROOT / canonical).read_text(encoding="utf-8")
        pointer = (ROOT / adapter).read_text(encoding="utf-8")
        assert canonical in instructions and canonical in pointer
        assert yaml.safe_load(main.split("---", 2)[1]) == yaml.safe_load(pointer.split("---", 2)[1])
    assert (ROOT / ".claude/skills/software-change/assets/change-request.md").is_file()


def test_ci_owns_its_documentation():
    """CI requirements and design belong to the independently packaged tool."""
    assert (ROOT / "docs/documentation-spec.md").is_file()
    assert (DOCS / "requirements/system.yml").is_file()
    assert not (ROOT / "docs/requirements/planning-targets.yml").exists()
    assert not (DOCS / "architecture-status.md").exists()
    assert not (ROOT / "docs/architecture-status.md").exists()
    assert (DOCS / "architecture.md").is_file()


def test_python_module_headers():
    """Each authored Python module has a valid navigation header and existing context links."""
    import yaml

    files = list(CI.glob("*.py"))
    for folder in (CI / "ci_tools", CI / "tests", CI / "features", ROOT / "src", ROOT / "tests"):
        files.extend(folder.rglob("*.py"))
    for path in sorted(files):
        relative = path.relative_to(ROOT)
        module = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        doc = ast.get_docstring(module) or ""
        lines = doc.splitlines()
        markers = [i for i, line in enumerate(lines) if line == "---"]
        assert len(markers) == 2 and markers[0] > 0, f"{relative}: missing module header"
        header = yaml.safe_load("\n".join(lines[markers[0] + 1 : markers[1]]))
        assert isinstance(header, dict), relative
        required = {"kind", "component", "purpose", "context"}
        assert required <= set(header), relative
        assert all(
            isinstance(header[key], str) and header[key].strip()
            for key in ("kind", "component", "purpose")
        ), relative
        assert header["kind"] in {
            "implementation",
            "tests",
            "unit_tests",
            "integration_tests",
            "test_support",
        }, relative
        context = header["context"]
        assert isinstance(context, dict) and context, relative
        for link in context.values():
            assert isinstance(link, str), relative
            target = Path(link.split("#", 1)[0])
            assert not target.is_absolute() and ".." not in target.parts, (relative, link)
            assert (ROOT / target).exists(), (relative, link)
