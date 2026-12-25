"""
---
kind: implementation
component: context
purpose: "Generate scoped navigation from source and requirement YAML without imports."
context:
  architecture: ci/docs/architecture/publication.md
  requirements: ci/docs/design/context.yml
---
"""

import argparse
import ast
import json
import posixpath
import re
import shutil
import subprocess
import tempfile
import tomllib
from collections import defaultdict
from pathlib import Path, PurePosixPath
from time import perf_counter
from urllib.parse import unquote, urlsplit

import yaml

from .header import module_purpose, parse_header

_SECTIONS = (
    "use-cases",
    "requirements",
    "module_requirements",
    "architecture",
    "modules",
    "tests",
)
_ID = r"[A-Za-z][A-Za-z0-9_-]*"
_NEED = re.compile(r":need:" + chr(96) + "(" + _ID + ")" + chr(96))
_REQ_ID = r"[a-z][a-z0-9-]*-[0-9]{2,}"
_UC_ID = r"uc[0-9]{2,}-[0-9]{2,}"
_UC_GROUP = r"(uc[0-9]{2,})-[a-z0-9]+(?:-[a-z0-9]+)*"
_SYS_ID = r"sys(?:[0-9]{2,})?-[0-9]{2,}"
_SYS_GROUP = r"(sys[0-9]{2,})-[a-z0-9]+(?:-[a-z0-9]+)*"
_IMPLEMENTS = re.compile(r"^Implements (" + _REQ_ID + r")\.$", re.M)
_TEST_ID = re.compile(r"^(" + _REQ_ID + r"(?:, " + _REQ_ID + r")*): ")
_LINK = re.compile(r"\[[^\]]+\]\(([^)\s]+)\)")
_FENCE = re.compile(r"^\s*(" + chr(96) + r"{3,}|~{3,})(.*)$")
_GENERATOR = "ci-context"


def _git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args])


def _write(root, path, value):
    target = root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(yaml.safe_dump(value, allow_unicode=True, sort_keys=False), encoding="utf-8")


def _summary(text):
    return next(
        (
            line.strip()[:240]
            for line in text.splitlines()
            if line.strip() and line.strip() != "---"
        ),
        "",
    )


def _owner(path, products):
    return next((prefix for prefix in products if prefix and path.startswith(prefix + "/")), "")


def _product(path, products):
    return products[_owner(path, products)]


def _products(root, paths):
    """Use existing package metadata; an unnamed working tree has one root product."""
    products = {"": "root"}
    for path in paths:
        if PurePosixPath(path).name != "pyproject.toml":
            continue
        file = root / path
        if not file.is_file():
            continue
        if file.is_symlink() or file.resolve() != file.absolute():
            raise ValueError("Symlink in product metadata: " + path)
        project = tomllib.loads(file.read_text(encoding="utf-8")).get("project", {})
        name = project.get("name")
        if name is None:
            continue
        if not isinstance(name, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*", name):
            raise ValueError("Invalid project name: " + path)
        prefix = PurePosixPath(path).parent.as_posix()
        products["" if prefix == "." else prefix] = name
    if len(set(products.values())) != len(products):
        raise ValueError("Duplicate project name in context")
    return dict(sorted(products.items(), key=lambda item: (-len(item[0]), item[0])))


def _component(path, item):
    name = item["metadata"].get("component")
    if isinstance(name, str) and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]*", name):
        return name.replace("_", "-").lower()
    stem = PurePosixPath(path).stem
    return re.sub(r"[^a-zA-Z0-9-]", "-", stem.removeprefix("test_")).lower().strip("-") or "module"


def _section(path, products):
    """Classify source relative to its nearest declared product."""
    owner = _owner(path, products)
    local = PurePosixPath(path).parts[len(PurePosixPath(owner).parts) :]
    if path.endswith(".py"):
        return "tests" if {"tests", "features"}.intersection(local) else "modules"
    if path.endswith(".feature") and "features" in local:
        return "tests"
    if (
        path.endswith(".yml")
        and len(local) == 3
        and local[:2]
        in (
            ("docs", "requirements"),
            ("docs", "design"),
            ("docs", "use-cases"),
        )
    ):
        return "use-cases" if local[1] == "use-cases" else "requirements"
    if path.endswith(".md") or local == ("docs", "api.yml"):
        return "architecture"
    return None


def _relation(record, role, target, *, anchor=""):
    if target:
        record["links"].append({"role": role, "target": target, "anchor": anchor})


def _relative(source, value, *, repository_relative=False):
    parsed = urlsplit(value)
    if parsed.scheme or parsed.netloc or parsed.path.startswith("/"):
        return None
    target = unquote(parsed.path)
    if not target:
        return source, parsed.fragment
    target = posixpath.normpath(
        target if repository_relative else posixpath.join(posixpath.dirname(source), target)
    )
    if target == ".." or target.startswith("../"):
        return None
    return target, parsed.fragment


def _metadata_links(record):
    header = record["metadata"]
    context = header.get("context", {})
    if not isinstance(context, dict):
        raise ValueError("context must be a mapping: " + record["source"])
    for key, value in context.items():
        if isinstance(value, str):
            target = _relative(record["source"], value, repository_relative=True)
            if target:
                _relation(record, "context:" + str(key), target[0], anchor=target[1])
    for key in ("catalog", "subject"):
        value = header.get(key)
        values = value if key == "subject" and isinstance(value, list) else [value]
        for entry in values:
            if isinstance(entry, str):
                path, _, symbol = entry.partition("::")
                if "/" in path or path.endswith((".py", ".md", ".yml", ".yaml")):
                    target = _relative(record["source"], path, repository_relative=True)
                    if target:
                        _relation(record, key, target[0], anchor=symbol or target[1])


def _contract(record, identity, role, line, **extra):
    if re.fullmatch(_ID, identity):
        record["contracts"].append({"id": identity, "role": role, "line": line, **extra})


def _test_functions(tree, prefix=""):
    """Find authored pytest functions without importing or collecting test modules."""
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.name.startswith("test_"):
                yield prefix + node.name, node
        elif isinstance(node, ast.ClassDef) and node.name.startswith("Test"):
            yield from _test_functions(node, prefix + node.name + ".")


def _pytest_cases(record, tree):
    """Retain test intent and the link to its original declaration."""
    names = {}
    calls = {}
    for name, node in _test_functions(tree):
        doc = ast.get_docstring(node) or ""
        purpose = _TEST_ID.sub("", doc, count=1)
        case = {"name": name, "line": node.lineno, "purpose": _summary(purpose) or None}
        if any(
            ast.unparse(decorator).startswith(("pytest.mark.parametrize(", "parametrize("))
            for decorator in node.decorator_list
        ):
            case["parametrized"] = True
        record["test_cases"].append(case)
        names[node] = name
        for child in ast.walk(node):
            if isinstance(child, ast.Call):
                calls[child] = name
    return names, calls


def _feature(record, text):
    """Index the authored English Gherkin feature and scenario headings."""
    record["description"] = record["summary"] = PurePosixPath(record["source"]).stem
    in_docstring = None
    pending = []
    for line, raw in enumerate(text.splitlines(), 1):
        content = raw.strip()
        if content.startswith(('"""', "```")):
            delimiter = content[:3]
            if in_docstring is None:
                in_docstring = delimiter
            elif in_docstring == delimiter:
                in_docstring = None
            continue
        if in_docstring is not None:
            continue
        if not content or content.startswith("#"):
            continue
        if content.startswith("@"):
            for tag in content.split():
                if tag.startswith("@verifies."):
                    identity = tag.removeprefix("@verifies.")
                    if not re.fullmatch(_REQ_ID, identity):
                        raise ValueError("Invalid scenario requirement ID: " + identity)
                    pending.append(identity)
            continue
        if content.startswith("Feature:"):
            record["description"] = record["summary"] = content.partition(":")[2].strip()
        match = re.fullmatch(
            r"(Scenario Outline|Scenario Template|Scenario|Example):\s*(.+)", content
        )
        if match:
            case = {"name": match[2], "line": line, "purpose": match[2]}
            if match[1] in ("Scenario Outline", "Scenario Template"):
                case["parametrized"] = True
            record["test_cases"].append(case)
            for identity in sorted(set(pending)):
                _contract(record, identity, "declared_test", line, symbol=case["name"])
        elif pending:
            raise ValueError("Requirement tags must precede a scenario: " + record["source"])
        pending = []
    if pending:
        raise ValueError("Requirement tags without a scenario: " + record["source"])


def _python(record, text):
    tree = ast.parse(text, filename=record["source"])
    doc = ast.get_docstring(tree) or ""
    record["metadata"] = parse_header(doc)
    record["description"] = record["metadata"].get("purpose", doc)
    record["summary"] = _summary(record["description"])

    def visit(node, prefix=""):
        for member in node.body:
            if isinstance(member, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                name = prefix + member.name
                if member.name.startswith("_"):
                    continue
                record["symbols"].append({"name": name, "line": member.lineno})
                if isinstance(member, ast.ClassDef):
                    visit(member, name + ".")

    visit(tree)
    names, calls = _pytest_cases(record, tree) if record["section"] == "tests" else ({}, {})
    # Read contract references only from authored docstrings, including private
    # constructors; never infer a contract from an arbitrary string constant.
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            doc = ast.get_docstring(node) or ""
            for identity in sorted(set(_NEED.findall(doc) + _IMPLEMENTS.findall(doc))):
                _contract(
                    record,
                    identity,
                    "source_reference",
                    getattr(node, "lineno", 1),
                    symbol=getattr(node, "name", ""),
                )
            match = _TEST_ID.match(doc)
            if match and node in names:
                extra = {"symbol": names[node]}
                for call in ast.walk(node):
                    if (
                        isinstance(call, ast.Call)
                        and isinstance(call.func, ast.Name)
                        and call.func.id == "record_case"
                        and call.args
                        and isinstance(call.args[0], ast.Constant)
                        and isinstance(call.args[0].value, str)
                    ):
                        extra["case"] = call.args[0].value
                        break
                for identity in sorted(set(match.group(1).split(", "))):
                    _contract(record, identity, "declared_test", node.lineno, **extra)
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "record_case"
            and len(node.args) >= 2
            and all(
                isinstance(arg, ast.Constant) and isinstance(arg.value, str)
                for arg in node.args[:2]
            )
        ):
            _contract(
                record,
                node.args[1].value,
                "declared_test",
                node.lineno,
                case=node.args[0].value,
                symbol=calls.get(node, ""),
            )


def _markdown(record, text, modules):
    profile = "change_request" if "/changes/CR-" in record["source"] else "markdown"
    record["metadata"] = parse_header(text, profile=profile) if text.startswith("---\n") else {}
    record["summary"] = next(
        (line[2:].strip()[:240] for line in text.splitlines() if line.startswith("# ")), ""
    )
    body = text.splitlines()
    if body and body[0] == "---":
        body = body[body.index("---", 1) + 1 :]
    intro = []
    for line in body:
        if line.startswith("# "):
            continue
        if line.startswith("##") or _FENCE.match(line):
            break
        if line.strip():
            intro.append(line)
        elif intro:
            break
    record["description"] = "\n".join(intro)
    fence = None
    directive = ""
    definition = ""
    native_design = ""
    for line_no, line in enumerate(text.splitlines(), 1):
        marker = _FENCE.match(line)
        if marker:
            token, rest = marker.groups()
            if fence is None:
                fence = token
                directive = rest.strip()
                definition = ""
            elif token[0] == fence[0] and len(token) >= len(fence) and not rest.strip():
                fence = None
                directive = definition = ""
            continue
        if fence:
            if directive.startswith(("{req}", "{design}")):
                if line.startswith(":id:"):
                    definition = line.split(":", 2)[2].strip()
                    _contract(
                        record,
                        definition,
                        "definition",
                        line_no,
                        kind="requirement" if directive.startswith("{req}") else "design",
                    )
                if line.startswith(":satisfies:"):
                    for identity in line.split(":", 2)[2].split(","):
                        _contract(record, identity.strip(), "satisfies", line_no, design=definition)
            continue
        heading = re.fullmatch(r"#{2,6}\s+((?:REQ|DES)_[A-Z0-9_]+)\s*", line)
        if line.startswith("#"):
            native_design = ""
        if heading:
            identity = heading.group(1)
            kind = "requirement" if identity.startswith("REQ_") else "design"
            _contract(record, identity, "definition", line_no, kind=kind)
            if kind == "design":
                native_design = identity
        if line.startswith("::: "):
            name = line[4:].strip()
            for target in modules.get(name, ()):
                _relation(record, "api_reference", target)
        for value in _LINK.findall(line):
            target = _relative(record["source"], value)
            if target:
                _relation(record, "markdown_link", target[0], anchor=target[1])
                if native_design and re.fullmatch(r"req_[a-z0-9_]+", target[1]):
                    _contract(record, target[1].upper(), "satisfies", line_no, design=native_design)


def _use_case_yaml(record, text, groups):
    from ..execution.yaml_loader import UniqueLoader

    source = record["source"]
    match = re.fullmatch(_UC_GROUP, PurePosixPath(source).stem)
    if not match:
        raise ValueError("Invalid use-case group filename: " + source)
    prefix = match.group(1)
    group_key = (record["product"], prefix)
    if group_key in groups:
        raise ValueError("Duplicate use-case group: " + source)
    groups.add(group_key)
    data = yaml.load(text, Loader=UniqueLoader)
    if not isinstance(data, dict) or not {"group", "use_cases"} <= data.keys() <= {
        "group",
        "description",
        "use_cases",
    }:
        raise ValueError("Invalid use-case group fields: " + source)

    def nonempty(value):
        return isinstance(value, str) and bool(value.strip())

    if not nonempty(data["group"]) or ("description" in data and not nonempty(data["description"])):
        raise ValueError("Invalid use-case group title or description: " + source)
    if not isinstance(data["use_cases"], list):
        raise ValueError("Use cases must be a list: " + source)
    record["summary"] = data["group"]
    record["description"] = data.get("description", "")
    seen = set()
    for row in data["use_cases"]:
        if not isinstance(row, dict):
            raise ValueError("Invalid use-case fields: " + source)
        required = {"id", "title", "actor", "goal"}
        if "goal" in row:
            allowed = required | {"status"}
        else:
            # Read the actor flow and optional alternatives.
            required = {"id", "title", "actor", "steps"}
            allowed = required | {"alternatives", "status"}
        if not required <= row.keys() <= allowed:
            raise ValueError("Invalid use-case fields: " + source)
        identity = row["id"]
        if (
            not isinstance(identity, str)
            or not re.fullmatch(prefix + r"-[0-9]{2,}", identity)
            or identity in seen
        ):
            raise ValueError("Invalid or duplicate use-case ID: " + source)
        seen.add(identity)
        if not all(nonempty(row[key]) for key in ("title", "actor")):
            raise ValueError("Use case needs a title and actor: " + identity)
        if "goal" in row and not nonempty(row["goal"]):
            raise ValueError("Use case needs a goal: " + identity)
        for key in ("steps", "alternatives"):
            if key in row and (
                not isinstance(row[key], list)
                or not row[key]
                or not all(nonempty(value) for value in row[key])
            ):
                raise ValueError("Invalid use-case " + key + ": " + identity)
        if "status" in row and row["status"] not in ("not-built", "partial", "deviates"):
            raise ValueError("Unknown use-case status: " + identity)
        _contract(
            record,
            identity,
            "definition",
            1,
            kind="use_case",
            **{k: v for k, v in row.items() if k != "id"},
        )


def _contract_key(product, identity):
    return (product, identity)


def _requirement_yaml(record, text, groups):
    # Reuse the existing safe, duplicate-key rejecting YAML loader.
    from ..execution.yaml_loader import UniqueLoader

    data = yaml.load(text, Loader=UniqueLoader)
    stem = PurePosixPath(record["source"]).stem
    group = re.fullmatch(_SYS_GROUP, stem)
    system = stem == "system" or group is not None
    if PurePosixPath(record["source"]).parent.name == "design" and system:
        raise ValueError("System requirements belong in docs/requirements/")
    if group:
        expected = {"group", "description", "requirements"}
    elif system:
        expected = {"requirements"}
    else:
        expected = {"component", "requirements"}
    if not isinstance(data, dict) or set(data) != expected:
        raise ValueError("Invalid requirements file: " + record["source"])
    if not system and data["component"] != stem:
        raise ValueError("Requirement component must match file name")
    rows = data["requirements"]
    if not isinstance(rows, list) or not rows:
        raise ValueError("Requirements must be a nonempty list")
    if group:
        key = (record["product"], group[1])
        if key in groups:
            raise ValueError("Duplicate system requirement group: " + record["source"])
        groups.add(key)
        if not all(
            isinstance(data[field], str) and data[field].strip()
            for field in ("group", "description")
        ):
            raise ValueError("System requirement group needs a title and description")
        record["requirement_group"] = group[1]
        record["summary"] = data["group"]
        record["description"] = data["description"]
    else:
        record["summary"] = "System requirements" if system else f"Requirements for {stem}"
    seen = set()
    for row in rows:
        if not isinstance(row, dict) or not {"id", "text"} <= row.keys() <= {
            "id",
            "text",
            "parent",
            "status",
            "cr",
            "note",
        }:
            raise ValueError("Invalid requirement fields")
        identity = row["id"]
        prefix = group[1] if group else "sys" if system else stem
        if (
            not isinstance(identity, str)
            or not re.fullmatch(re.escape(prefix) + r"-[0-9]{2,}", identity)
            or identity in seen
        ):
            raise ValueError("Invalid or duplicate requirement ID")
        seen.add(identity)
        if not isinstance(row["text"], str) or not row["text"].strip():
            raise ValueError("Requirement text must be nonempty")
        if "status" in row and row["status"] not in ("not-built", "partial", "deviates"):
            raise ValueError("Unknown requirement status")
        if row.get("status") in ("partial", "deviates") and not row.get("note"):
            raise ValueError("Requirement exception needs a note")
        parent = row.get("parent")
        if system:
            parents = (
                [] if "parent" not in row else parent if isinstance(parent, list) else [parent]
            )
            if "parent" in row and (
                not parents
                or not all(
                    isinstance(value, str) and re.fullmatch(_UC_ID, value) for value in parents
                )
                or len(set(parents)) != len(parents)
            ):
                raise ValueError("Invalid system requirement parent")
        else:
            if parent == "architecture":
                if not row.get("note"):
                    raise ValueError("Architecture parent needs a note")
                parents = []
            else:
                parents = parent if isinstance(parent, list) else [parent]
                if (
                    not parents
                    or not all(
                        isinstance(value, str) and re.fullmatch(_SYS_ID, value) for value in parents
                    )
                    or len(set(parents)) != len(parents)
                ):
                    raise ValueError("Invalid module requirement parent")
        _contract(
            record,
            identity,
            "definition",
            1,
            kind="requirement",
            **{k: v for k, v in row.items() if k != "id"},
        )
        for value in parents:
            _contract(record, value, "parent", 1, child=identity)


def _module_names(path):
    parts = list(PurePosixPath(path).with_suffix("").parts)
    if parts[0] == "src":
        parts = parts[1:]
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def _visible_paths(root):
    paths = _git(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard")
    result = []
    for path in sorted(set(paths.decode("utf-8").split("\0"))):
        parts = PurePosixPath(path).parts
        if not parts or any(
            part.startswith(".") or part in ("build", "dist", "__pycache__") for part in parts
        ):
            continue
        if "changes" in parts and "docs" in parts:
            continue
        result.append(path)
    return result


def _entries(root, paths, products):
    result = []
    for path in paths:
        source = root / path
        if _section(path, products) is None or not source.is_file():
            continue
        if source.resolve() != source.absolute():
            raise ValueError("Symlink in context input: " + path)
        result.append(path)
    return result


def _relation_values(item, role):
    value = item["metadata"][role]
    values = value if isinstance(value, list) else [value]
    if (
        not values
        or any(not isinstance(v, str) or not v.strip() for v in values)
        or len(set(values)) != len(values)
    ):
        raise ValueError("Invalid " + role + " relation: " + item["source"])
    return values


def _typed_contracts(item):
    for relation, role, section in (
        ("implements", "source_reference", "modules"),
        ("verifies", "declared_test", "tests"),
    ):
        if relation not in item["metadata"]:
            continue
        path = item["source"]
        if item["section"] != section:
            raise ValueError("Invalid relation source: " + relation + ": " + path)
        for identity in _relation_values(item, relation):
            if not re.fullmatch(_REQ_ID, identity) or (
                relation == "implements" and re.fullmatch(_UC_ID, identity)
            ):
                raise ValueError("Invalid " + relation + " target: " + identity)
            _contract(item, identity, role, 1)


def _compact_module(item):
    """Emit file, symbol and declared navigation links, not copied docstrings.

    Implements context-04.
    Implements context-05.
    """
    result = {"source": item["source"], "purpose": _summary(item["summary"])}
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
    """List authored tests separately from execution results.

    Implements context-07.
    """
    result = {"source": item["source"], "purpose": _summary(item["summary"])}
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


def _read_records(root: Path, paths, products) -> tuple[dict, dict]:
    """Read source files and collect their authored contracts."""
    paths = _entries(root, paths, products)
    modules = defaultdict(list)
    test_names = defaultdict(list)
    for path in paths:
        if _section(path, products) in ("modules", "tests"):
            modules[_module_names(path)].append(path)
            if PurePosixPath(path).name.startswith("test_"):
                test_names[(_product(path, products), PurePosixPath(path).stem)].append(path)
    records = {}
    contracts = defaultdict(list)
    groups = set()
    for path in paths:
        section = _section(path, products)
        product = _product(path, products)
        text = (root / path).read_text(encoding="utf-8")
        item = {
            "source": path,
            "product": product,
            "section": section,
            "summary": "",
            "metadata": {},
            "symbols": [],
            "test_cases": [],
            "links": [],
            "backlinks": [],
            "contracts": [],
        }
        if path.endswith(".feature"):
            _feature(item, text)
        elif section in ("modules", "tests"):
            _python(item, text)
            stem = PurePosixPath(path).stem
            if not stem.startswith("test_") and stem not in ("__init__", "conftest"):
                for candidate in test_names.get((product, "test_" + stem), ()):
                    _relation(item, "test_candidate", candidate)
        elif section == "use-cases":
            _use_case_yaml(item, text, groups)
        elif section == "requirements":
            _requirement_yaml(item, text, groups)
        elif path.endswith(".yml"):
            item["summary"] = "Public API"
            item["metadata"] = {"kind": "api", "component": product}
        else:
            _markdown(item, text, modules)
        _metadata_links(item)
        _typed_contracts(item)
        if isinstance(item["metadata"].get("purpose"), str):
            item["summary"] = item["metadata"]["purpose"]
        for contract in item["contracts"]:
            key = _contract_key(product, contract["id"])
            contracts[key].append({"source": path, **contract})
            contract["key"] = key
        records[path] = item
    return records, contracts


def _validate_contracts(contracts: dict) -> None:
    """Reject invalid contract definitions and parent relationships."""
    for key, references in contracts.items():
        identity = references[0]["id"]
        if re.fullmatch(_REQ_ID, identity):
            definitions = [r for r in references if r["role"] == "definition"]
            if len(definitions) != 1:
                raise ValueError("Unknown or duplicate requirement: " + "/".join(key))
            if re.fullmatch(_UC_ID, identity):
                if definitions[0]["kind"] != "use_case":
                    raise ValueError("Use-case parent must refer to a use case: " + "/".join(key))
                if any(
                    r["role"] == "parent" and not re.fullmatch(_SYS_ID, r["child"])
                    for r in references
                ):
                    raise ValueError("Use-case children must be system requirements")
            elif any(r["role"] == "parent" for r in references) and not re.fullmatch(
                _SYS_ID, identity
            ):
                raise ValueError("Module requirement parent must be a system requirement")


def _validate_software_links(records: dict) -> None:
    """Resolve declared software relationships against existing source symbols."""
    # Typed software links are distinct from general navigation metadata.
    for path, item in records.items():
        for role in ("tests", "depends_on"):
            if role not in item["metadata"]:
                continue
            if item["section"] != ("tests" if role == "tests" else "modules"):
                raise ValueError("Invalid relation source: " + role + ": " + path)
            values = _relation_values(item, role)
            for value in values:
                target, _, symbol = value.partition("::")
                if (
                    target not in records
                    or records[target]["section"] != "modules"
                    or records[target]["product"] != item["product"]
                    or target == path
                ):
                    raise ValueError("Invalid " + role + " target: " + value)
                if symbol and not any(
                    member["name"] == symbol for member in records[target]["symbols"]
                ):
                    raise ValueError("Invalid " + role + " symbol: " + value)
                _relation(item, role, target, anchor=symbol)


def _resolve_links(records: dict) -> None:
    """Derive reverse navigation links from validated references."""
    for path, item in records.items():
        for link in item["links"]:
            if link["target"] in records:
                records[link["target"]]["backlinks"].append(
                    {"source": path, "role": link["role"], "anchor": link["anchor"]}
                )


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


def _write_index(destination, records, contracts, products):
    """Write one compact file per navigation section, with product-local identities."""
    sections = {section: {} for section in _SECTIONS}

    def mapping(section, product):
        return sections[section].setdefault(product, {})

    for path, item in records.items():
        product, section = item["product"], item["section"]
        if section == "use-cases":
            cases = []
            for definition in item["contracts"]:
                refs = contracts[definition["key"]]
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
            mapping(section, product)[PurePosixPath(path).stem] = {
                "source": path,
                "title": item["summary"],
                "use_cases": cases,
            }
        elif section == "modules":
            item["declared_tests"] = sorted(
                {
                    ref["source"]
                    for contract in item["contracts"]
                    if contract["role"] == "source_reference"
                    for ref in contracts[contract["key"]]
                    if ref["role"] == "declared_test"
                }
            )
            mapping(section, product).setdefault(_component(path, item), []).append(
                _compact_module(item)
            )
        elif section == "tests":
            mapping(section, product).setdefault(_component(path, item), []).append(
                _compact_test(item)
            )
        elif section == "architecture":
            sections[section].setdefault(product, []).append(
                {
                    "source": path,
                    "purpose": _summary(item["summary"] or item.get("description", "")),
                }
            )
    for (product, identity), refs in sorted(contracts.items()):
        if not re.fullmatch(_UC_ID, identity):
            section = (
                "requirements"
                if re.fullmatch(_SYS_ID, identity) or identity.startswith("REQ_")
                else "module_requirements"
            )
            mapping(section, product)[identity] = _compact_requirement(refs)

    for section, entries in sections.items():
        _write(destination, section + ".yml", {"products": entries})
    _write(
        destination,
        "_catalog.yml",
        {
            "products": [
                {"name": name, "root": prefix or "."} for prefix, name in sorted(products.items())
            ],
            "sections": {section: section + ".yml" for section in _SECTIONS},
        },
    )


def _build_index(root: Path, destination: Path, revision: str, state: str) -> int:
    paths = _visible_paths(root)
    products = _products(root, paths)
    records, contracts = _read_records(root, paths, products)
    _validate_contracts(contracts)
    _validate_software_links(records)
    _resolve_links(records)
    _write_index(destination, records, contracts, products)
    _write(
        destination,
        "_manifest.yml",
        {
            "schema_version": 5,
            "generator": _GENERATOR,
            "source_revision": revision,
            "source_state": state,
            "entry": "_catalog.yml",
            "source_files": len(records),
            "contract_ids": len(contracts),
        },
    )
    return len(records)


def generate(root: Path) -> dict:
    """Replace only generated context output after a complete source scan.

    Implements context-01.
    Implements context-02.
    Implements context-03.
    """
    root = root.resolve()
    if Path(_git(root, "rev-parse", "--show-toplevel").decode().strip()).resolve() != root:
        raise ValueError("--root must be the Git working tree root")
    start = perf_counter()
    revision = _git(root, "rev-parse", "HEAD").decode().strip()
    state = (
        "dirty"
        if _git(root, "status", "--porcelain", "--untracked-files=normal").strip()
        else "clean"
    )
    build = root / "build"
    output = build / "context"
    if build.is_symlink() or output.is_symlink():
        raise ValueError("Context output must not be a symlink")
    build.mkdir(exist_ok=True)
    if output.exists():
        manifest = output / "_manifest.yml"
        if not manifest.exists():
            manifest = output / "manifest.yml"
        if (
            manifest.is_symlink()
            or not manifest.is_file()
            or yaml.safe_load(manifest.read_text(encoding="utf-8")).get("generator") != _GENERATOR
        ):
            raise ValueError("Refusing to overwrite an unrelated context directory")
    with tempfile.TemporaryDirectory(prefix="context-", dir=build) as temp:
        staging = Path(temp) / "generated"
        count = _build_index(root, staging, revision, state)
        generated = [p for p in staging.rglob("*") if p.is_file()]
        size = sum(p.stat().st_size for p in generated)
        if output.exists():
            shutil.rmtree(output)
        staging.rename(output)
    return {
        "output": str(output),
        "source_files": count,
        "generated_files": len(generated),
        "bytes": size,
        "duration_s": round(perf_counter() - start, 6),
    }


def context_cli(argv: list[str]) -> int:
    """Generate the local navigation tree and print only compact measurements."""
    parser = argparse.ArgumentParser(description=module_purpose(__doc__))
    parser.add_argument("--root", type=Path, default=Path.cwd())
    args = parser.parse_args(argv)
    print(json.dumps(generate(args.root), indent=2))
    return 0
