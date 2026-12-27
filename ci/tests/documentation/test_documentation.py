"""
---
kind: tests
component: documentation
purpose: "Check that documentation lives with the code and follows the agreed layout."
context:
  architecture: ci/docs/architecture.md
---
"""

import ast
import subprocess
from pathlib import Path

import pytest

from ci.ci_tools.documentation.header import module_purpose, parse_header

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
    for folder in (DOCS, ROOT / "docs"):
        for path in folder.rglob("*.md"):
            content = path.read_text(encoding="utf-8")
            relative = str(path.relative_to(ROOT))
            assert content.startswith("---\n"), relative
            _, _, body = content.split("---", 2)
            profile = (
                "change_request"
                if path.parent.name == "changes" and path.name.startswith("CR-")
                else "markdown"
            )
            try:
                parse_header(content, profile=profile, required=True)
            except ValueError as exc:
                raise AssertionError(f"{relative}: {exc}") from exc
            assert body.lstrip().startswith("# "), relative


def test_claude_is_canonical():
    """Both agent entry points resolve to one skill procedure."""
    import yaml

    instructions = (ROOT / "CLAUDE.md").read_text(encoding="utf-8")
    assert "CLAUDE.md" in (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    for name in (
        "software-change",
        "operate-ci",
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
    """sys07-01: CI requirements and design belong to the independently packaged tool."""
    assert (ROOT / "docs/documentation-spec.md").is_file()
    groups = sorted((DOCS / "requirements").glob("sys[0-9]*-*.yml"))
    assert groups == sorted((DOCS / "requirements").glob("*.yml"))
    assert groups
    assert not (DOCS / "requirements/system").exists()
    assert sorted((DOCS / "design").glob("*.yml"))
    assert not (ROOT / "docs/requirements/planning-targets.yml").exists()
    assert not (DOCS / "architecture-status.md").exists()
    assert not (ROOT / "docs/architecture-status.md").exists()
    assert (DOCS / "architecture.md").is_file()


def test_python_module_headers():
    """context-06: Each authored Python module has a valid navigation header and existing context links."""
    files = list(CI.glob("*.py"))
    for folder in (CI / "ci_tools", CI / "tests", CI / "features", ROOT / "src", ROOT / "tests"):
        files.extend(folder.rglob("*.py"))
    missing = []
    for path in sorted(files):
        relative = path.relative_to(ROOT)
        module = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        doc = ast.get_docstring(module) or ""
        try:
            header = parse_header(doc, required=True)
        except ValueError as exc:
            raise AssertionError(f"{relative}: {exc}") from exc
        for link in header["context"].values():
            target = Path(link.split("#", 1)[0])
            assert not target.is_absolute() and ".." not in target.parts, (relative, link)
            if not (ROOT / target).exists():
                missing.append(f"{relative}: {link}")
    assert not missing, "\n".join(missing)


VALID_HEADER = """---
kind: implementation
component: example
purpose: >-
  Validate a request and return
  its observed result.
context:
  architecture: docs/architecture.md
---
"""


def test_header_purpose_is_canonical():
    """context-06: The YAML purpose is also the CLI description."""
    expected = "Validate a request and return its observed result."
    assert parse_header(VALID_HEADER, required=True)["purpose"] == expected
    assert module_purpose(VALID_HEADER) == expected
    assert parse_header("External module.") == {}


@pytest.mark.parametrize(
    "old,new,diagnostic",
    [
        ("component: example", "component: example\nextra: unexpected", "Unknown"),
        ("component: example", "component: example\ncomponent: repeated", "unique"),
        ("component: example", "component: 123", "Invalid"),
        ("component: example\n", "", "Missing"),
        ("kind: implementation", "kind: unsupported", "Invalid"),
        ("context:\n  architecture: docs/architecture.md", "context: []", "Invalid"),
        ("---\nkind:", "Duplicate description.\n---\nkind:", "layout"),
    ],
)
def test_invalid_header_is_rejected(old, new, diagnostic):
    """context-06: Reject malformed or nonconforming authored metadata."""
    assert old in VALID_HEADER
    with pytest.raises(ValueError, match=diagnostic):
        parse_header(VALID_HEADER.replace(old, new, 1), required=True)


def test_change_request_template_matches_header_api():
    """context-06: The authoring template conforms to the formal header profile."""
    template = (ROOT / ".claude/skills/software-change/assets/change-request.md").read_text(
        encoding="utf-8"
    )
    assert parse_header(template, profile="change_request", required=True)["status"] == "planned"
    with pytest.raises(ValueError, match="Invalid documentation header value: status"):
        parse_header(
            template.replace("status: planned", "status: unknown"),
            profile="change_request",
            required=True,
        )


@pytest.mark.parametrize(
    "command,module",
    [
        ("context", "documentation/context.py"),
        ("hosted-publication", "publication/hosted_publication.py"),
        ("release", "publication/release/operation.py"),
        ("stage", "publication/release/stage.py"),
        ("timing", "reporting/hosted.py"),
        ("report", "reporting/summary.py"),
        ("cleanup", "repository/cleanup/operation.py"),
        ("merge", "repository/merge/operation.py"),
        ("partition", "storage/partition.py"),
    ],
)
def test_cli_help_uses_header_purpose(command, module):
    """context-06: CLI help uses the YAML purpose, not the metadata block."""
    source = (CI / "ci_tools" / module).read_text(encoding="utf-8")
    purpose = module_purpose(ast.get_docstring(ast.parse(source)))
    result = subprocess.run(
        ["python", "-m", "ci", command, "--help"],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    assert " ".join(purpose.split()) in " ".join(result.stdout.split())
    assert "kind:" not in result.stdout and "component:" not in result.stdout


@pytest.mark.parametrize("command", [[], ["remote"], ["check-route"]])
def test_cli_help_does_not_execute_operation(command):
    """Show command help without reading native event data or performing a repository operation."""
    result = subprocess.run(
        ["python", "-m", "ci", *command, "--help"],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    assert "usage:" in result.stdout.lower()
    if not command:
        assert all(name in result.stdout for name in ("job", "remote", "check-route"))
