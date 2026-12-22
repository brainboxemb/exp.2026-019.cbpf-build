"""Check source-owned interface documentation and the verification inventory.

These structural checks deliberately do not attempt to judge prose quality.
Strict MkDocs generation exercises the actual reference renderer separately.
"""

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
CI = ROOT / "ci"
DOCS = ROOT / "docs"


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


def test_verification_describes_every_test_module():
    """Every tooling test module belongs to the single verification specification."""
    spec = (DOCS / "verification.md").read_text(encoding="utf-8")
    missing = [
        path.relative_to(CI / "tests").as_posix()
        for path in sorted((CI / "tests").rglob("test_*.py"))
        if f"`{path.relative_to(CI / 'tests').as_posix()}`" not in spec
    ]
    assert not missing, "\n".join(missing)


def test_reference_covers_all_implementation_modules():
    """The rendered reference names each implementation module once."""
    references = "\n".join(p.read_text(encoding="utf-8")
                           for p in (DOCS / "reference").glob("*.md"))
    directives = [line.removeprefix("::: ").strip() for line in references.splitlines()
                  if line.startswith("::: ")]
    expected = {
        ".".join(path.relative_to(ROOT).with_suffix("").parts)
        for path in (CI / "ci_tools").rglob("*.py") if path.name != "__init__.py"
    } | {"demo_library"}
    assert set(directives) == expected
    assert len(directives) == len(expected)


def test_claude_is_canonical():
    """Both agent entry points resolve to one skill procedure."""
    import yaml

    instructions = (ROOT / "CLAUDE.md").read_text(encoding="utf-8")
    assert "CLAUDE.md" in (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    for name in ("software-change", "write-document", "write-test", "document-code",
                 "skill-authoring", "write-architecture"):
        canonical = f".claude/skills/{name}/SKILL.md"
        adapter = f".agents/skills/{name}/SKILL.md"
        main = (ROOT / canonical).read_text(encoding="utf-8")
        pointer = (ROOT / adapter).read_text(encoding="utf-8")
        assert canonical in instructions and canonical in pointer
        assert yaml.safe_load(main.split("---", 2)[1]) == yaml.safe_load(pointer.split("---", 2)[1])
    assert (ROOT / ".claude/skills/software-change/assets/change-request.md").is_file()


def test_architecture_has_status_rows():
    """Every documented package has an explicit implementation status."""
    status = (DOCS / "architecture-status.md").read_text(encoding="utf-8")
    rows = {line.split("|")[1].strip(): line.split("|")[2].strip()
            for line in status.splitlines() if line.startswith("| ") and line.count("|") == 5}
    for path in (CI / "ci_tools").iterdir():
        if path.is_dir() and (path / "__init__.py").is_file():
            assert rows[path.name] in {"not-built", "partial", "built", "deviates"}
    assert {"model", "cli"} <= rows.keys()
