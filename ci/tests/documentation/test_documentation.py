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
