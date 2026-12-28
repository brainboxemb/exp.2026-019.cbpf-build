"""Read and write source fixtures and generated navigation files."""

import subprocess

import yaml


def git(root, *args):
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)


def write(root, path, content):
    target = root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")


def read(root, path):
    return yaml.safe_load((root / "build/context" / path).read_text(encoding="utf-8"))


def section(root, name, product="root"):
    return read(root, name + ".yml")["products"][product]


def define_products(root):
    write(root, "pyproject.toml", '[project]\nname = "demo"\n')
    write(root, "ci/pyproject.toml", '[project]\nname = "tools"\n')
