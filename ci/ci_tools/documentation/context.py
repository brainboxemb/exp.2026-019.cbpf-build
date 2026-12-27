"""
---
kind: implementation
component: context
purpose: >-
  Write the eight navigation YAML files under build/context from the source files and their links.
  Replace the previous generated directory only after the new index has been built.
context:
  architecture: ci/docs/architecture/publication.md
  requirements: ci/docs/design/context.yml
depends_on: ci/ci_tools/documentation/context_sources.py
---
"""

import argparse
import json
import re
import shutil
import tempfile
from pathlib import Path, PurePosixPath
from time import perf_counter

import yaml

from .context_sources import contract_section, git_query, load_sources, short_summary
from .header import module_purpose

_SECTIONS = (
    "use-cases",
    "requirements",
    "module_requirements",
    "architecture",
    "modules",
    "tests",
)
_GENERATOR = "ci-context"


def _write(root, path, value):
    target = root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(yaml.safe_dump(value, allow_unicode=True, sort_keys=False), encoding="utf-8")


def _component(path, item):
    name = item["metadata"].get("component")
    if isinstance(name, str) and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]*", name):
        return name.replace("_", "-").lower()
    stem = PurePosixPath(path).stem
    return re.sub(r"[^a-zA-Z0-9-]", "-", stem.removeprefix("test_")).lower().strip("-") or "module"


def _compact_module(item):
    """List a module's path, functions, classes and links without copying its full docstrings.

    Implements context-04.
    Implements context-05.
    """
    result = {"source": item["source"], "purpose": short_summary(item["summary"])}
    documents = sorted(
        {
            link["target"] + ("#" + link["anchor"] if link["anchor"] else "")
            for link in item["links"]
            if link["role"] not in ("test_candidate", "depends_on", "tests")
        }
        | {
            link["source"] + ("#" + link["anchor"] if link["anchor"] else "")
            for link in item["backlinks"]
            if link["role"] == "api_reference"
        }
    )
    requirements = sorted(
        {contract["id"] for contract in item["contracts"] if contract["role"] == "source_reference"}
    )
    direct = {link["source"] for link in item["backlinks"] if link["role"] == "tests"}
    declared = set(item["declared_tests"]) - direct
    candidates = (
        {link["target"] for link in item["links"] if link["role"] == "test_candidate"}
        - declared
        - direct
    )
    dependencies = sorted(
        {
            link["target"] + ("::" + link["anchor"] if link["anchor"] else "")
            for link in item["links"]
            if link["role"] == "depends_on"
        }
    )
    users = sorted({link["source"] for link in item["backlinks"] if link["role"] == "depends_on"})
    for key, values in (
        ("symbols", [symbol["name"] for symbol in item["symbols"]]),
        ("implements", requirements),
        ("documents", documents),
        ("tested_by", sorted(direct)),
        ("depends_on", dependencies),
        ("used_by", users),
        ("requirement_tests", sorted(declared)),
        ("candidate_tests", sorted(candidates)),
    ):
        if values:
            result[key] = values
    return result


def _compact_test(item):
    """List test functions and scenarios, not the results of running them.

    Implements context-07.
    """
    result = {"source": item["source"], "purpose": short_summary(item["summary"])}
    verifies = sorted({r["id"] for r in item["contracts"] if r["role"] == "declared_test"})
    subjects = sorted(
        {
            link["target"] + ("::" + link["anchor"] if link["anchor"] else "")
            for link in item["links"]
            if link["role"] == "tests"
        }
    )
    if verifies:
        result["verifies"] = verifies
    if subjects:
        result["tests"] = subjects
    cases = []
    for case in item["test_cases"]:
        references = [
            ref
            for ref in item["contracts"]
            if ref["role"] == "declared_test" and ref.get("symbol") == case["name"]
        ]
        identities = sorted({ref["id"] for ref in references})
        cases.append({**case, "verifies": identities})
    if cases:
        result["cases"] = cases
    return result


def _test_locations(refs):
    locations = {}
    for ref in refs:
        if ref["role"] != "declared_test":
            continue
        location = {"source": ref["source"]}
        if ref["line"] > 1:
            location["line"] = ref["line"]
        if ref.get("case"):
            location["case"] = ref["case"]
        if ref.get("symbol"):
            location["test"] = ref["symbol"]
        key = (ref["source"], ref["line"], ref.get("case", ""))
        locations[key] = location
    return [locations[key] for key in sorted(locations)]


def _compact_requirement(refs):
    result = {}
    definition = next((r for r in refs if r["role"] == "definition"), None)
    if definition:
        result["source"] = definition["source"]
        for field in ("parent", "status"):
            if field in definition:
                result[field] = definition[field]
    for key, values in (
        ("derived_requirements", sorted({r["child"] for r in refs if r["role"] == "parent"})),
        (
            "implemented_by",
            sorted(
                {
                    r["source"] + ("::" + r["symbol"] if r.get("symbol") else "")
                    for r in refs
                    if r["role"] == "source_reference"
                }
            ),
        ),
        ("verified_by", _test_locations(refs)),
        (
            "satisfied_by",
            sorted({r["source"] + "#" + r["design"] for r in refs if r["role"] == "satisfies"}),
        ),
    ):
        if values:
            result[key] = values
    return result


class ContextIndex:
    """Group validated source and requirement records into the navigation sections."""

    def __init__(self, root: Path) -> None:
        self.records, self.contracts, self.products = load_sources(root)
        self.sections = {section: {} for section in _SECTIONS}

    def _mapping(self, section: str, product: str) -> dict:
        return self.sections[section].setdefault(product, {})

    def _add_source(self, path: str, item: dict) -> None:
        product, section = item["product"], item["section"]
        if section == "use-cases":
            cases = []
            for definition in item["contracts"]:
                refs = self.contracts[definition["key"]]
                cases.append(
                    {
                        "id": definition["id"],
                        "title": definition["title"],
                        "system_requirements": sorted(
                            {r["child"] for r in refs if r["role"] == "parent"}
                        ),
                        "declared_tests": _test_locations(refs),
                    }
                )
            self._mapping(section, product)[PurePosixPath(path).stem] = {
                "source": path,
                "title": item["summary"],
                "use_cases": cases,
            }
        elif section == "modules":
            declared_tests = sorted(
                {
                    ref["source"]
                    for contract in item["contracts"]
                    if contract["role"] == "source_reference"
                    for ref in self.contracts[contract["key"]]
                    if ref["role"] == "declared_test"
                }
            )
            module = _compact_module({**item, "declared_tests": declared_tests})
            self._mapping(section, product).setdefault(_component(path, item), []).append(module)
        elif section == "tests":
            self._mapping(section, product).setdefault(_component(path, item), []).append(
                _compact_test(item)
            )
        elif section == "architecture":
            self.sections[section].setdefault(product, []).append(
                {
                    "source": path,
                    "purpose": short_summary(item["summary"] or item.get("description", "")),
                }
            )

    def write(self, destination: Path, revision: str, state: str) -> int:
        """Write the eight YAML files from this index and return the source count."""
        self.sections = {section: {} for section in _SECTIONS}
        for path, item in self.records.items():
            self._add_source(path, item)
        for (product, identity), refs in sorted(self.contracts.items()):
            section = contract_section(identity)
            if section is not None:
                self._mapping(section, product)[identity] = _compact_requirement(refs)
        for section, entries in self.sections.items():
            _write(destination, section + ".yml", {"products": entries})
        _write(
            destination,
            "_catalog.yml",
            {
                "products": [
                    {"name": name, "root": prefix or "."}
                    for prefix, name in sorted(self.products.items())
                ],
                "sections": {section: section + ".yml" for section in _SECTIONS},
            },
        )
        _write(
            destination,
            "_manifest.yml",
            {
                "schema_version": 5,
                "generator": _GENERATOR,
                "source_revision": revision,
                "source_state": state,
                "entry": "_catalog.yml",
                "source_files": len(self.records),
                "contract_ids": len(self.contracts),
            },
        )
        return len(self.records)


class ContextGenerator:
    """Generate the navigation index for one Git working tree."""

    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        self.build = self.root / "build"
        self.output = self.build / "context"

    def _check_output(self) -> None:
        """Allow replacement only when the previous directory belongs to this generator."""
        if self.build.is_symlink() or self.output.is_symlink():
            raise ValueError("Context output must not be a symlink")
        self.build.mkdir(exist_ok=True)
        if not self.output.exists():
            return
        manifest = self.output / "_manifest.yml"
        if not manifest.exists():
            manifest = self.output / "manifest.yml"
        if manifest.is_symlink() or not manifest.is_file():
            raise ValueError("Refusing to overwrite an unrelated context directory")
        try:
            previous = yaml.safe_load(manifest.read_text(encoding="utf-8"))
        except yaml.YAMLError as exc:
            raise ValueError("Refusing to overwrite an unrelated context directory") from exc
        if not isinstance(previous, dict) or previous.get("generator") != _GENERATOR:
            raise ValueError("Refusing to overwrite an unrelated context directory")

    def run(self) -> dict:
        """Read the current checkout and replace its index after validation succeeds.

        Implements context-01.
        Implements context-02.
        Implements context-03.
        """
        top = git_query(self.root, "rev-parse", "--show-toplevel").decode().strip()
        if Path(top).resolve() != self.root:
            raise ValueError("--root must be the Git working tree root")
        start = perf_counter()
        revision = git_query(self.root, "rev-parse", "HEAD").decode().strip()
        state = (
            "dirty"
            if git_query(self.root, "status", "--porcelain", "--untracked-files=normal").strip()
            else "clean"
        )
        self._check_output()
        index = ContextIndex(self.root)
        with tempfile.TemporaryDirectory(prefix="context-", dir=self.build) as temp:
            staging = Path(temp) / "generated"
            count = index.write(staging, revision, state)
            generated = [p for p in staging.rglob("*") if p.is_file()]
            size = sum(p.stat().st_size for p in generated)
            if self.output.exists():
                shutil.rmtree(self.output)
            staging.rename(self.output)
        return {
            "output": str(self.output),
            "source_files": count,
            "generated_files": len(generated),
            "bytes": size,
            "duration_s": round(perf_counter() - start, 6),
        }


def generate(root: Path) -> dict:
    """Generate the index for the requested working tree."""
    return ContextGenerator(root).run()


def context_cli(argv: list[str]) -> int:
    """Generate build/context and print the file count, size and elapsed time.

    Implements cli-01.
    """
    parser = argparse.ArgumentParser(description=module_purpose(__doc__))
    parser.add_argument("--root", type=Path, default=Path.cwd())
    args = parser.parse_args(argv)
    print(json.dumps(generate(args.root), indent=2))
    return 0
