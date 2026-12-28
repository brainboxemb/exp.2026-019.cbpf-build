"""
---
kind: test_support
component: context-fixtures
purpose: Read and write source fixtures and generated navigation files.
subject: ci/tests
context:
  architecture: ci/docs/architecture/publication.md
---
"""

import subprocess

import yaml


def git(root, *args):
    """Run Git against the temporary source checkout."""
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)


def write(root, path, content):
    """Write a source fixture, creating its parent directories if needed."""
    target = root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")


def read(root, path):
    """Read one generated YAML navigation file."""
    return yaml.safe_load((root / "build/context" / path).read_text(encoding="utf-8"))


def section(root, name, product="root"):
    """Return one product's section from the generated navigation index."""
    return read(root, name + ".yml")["products"][product]


def define_products(root):
    """Declare two products with independent source roots."""
    write(root, "pyproject.toml", '[project]\nname = "demo"\n')
    write(root, "ci/pyproject.toml", '[project]\nname = "tools"\n')


def write_use_cases(root, prefix=""):
    """Provide one numbered group containing a linked and an unlinked case."""
    write(
        root,
        prefix + "docs/use-cases/uc01-example.yml",
        "group: Example\nuse_cases:\n"
        "  - id: uc01-01\n    title: Run example\n    actor: Developer\n"
        "    steps: [Receive the operation result.]\n"
        "  - id: uc01-02\n    title: Run another example\n    actor: Developer\n"
        "    steps: [Receive another operation result.]\n",
    )
