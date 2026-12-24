"""
---
kind: implementation
component: context
purpose: "Generate scoped navigation from source and requirement YAML without imports."
context:
  architecture: ci/docs/architecture/publication.md
  requirements: ci/docs/requirements/context.yml
---
"""

import argparse
import ast
import hashlib
import json
import posixpath
import re
import shutil
import subprocess
import tempfile
from collections import defaultdict
from pathlib import Path, PurePosixPath
from time import perf_counter
from urllib.parse import unquote, urlsplit

import yaml

from .header import module_purpose, parse_header

_PAGE_SIZE = 100
_ID = r"[A-Za-z][A-Za-z0-9_-]*"
_NEED = re.compile(r":need:" + chr(96) + "(" + _ID + ")" + chr(96))
_REQ_ID = r"[a-z][a-z0-9-]*-[0-9]{2,}"
_UC_ID = r"uc[0-9]{2,}-[0-9]{2,}"
_UC_GROUP = r"(uc[0-9]{2,})-[a-z0-9]+(?:-[a-z0-9]+)*"
_SYS_GROUP = r"(sys[0-9]{2,})-[a-z0-9]+(?:-[a-z0-9]+)*"
_IMPLEMENTS = re.compile(r"^Implements (" + _REQ_ID + r")\.$", re.M)
_TEST_ID = re.compile(r"^(" + _REQ_ID + r"): ")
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


def _product(path):
    return "ci" if path.startswith("ci/") else "consumer"


def _component(path, item):
    name = item["metadata"].get("component")
    if isinstance(name, str) and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]*", name):
        return name.replace("_", "-").lower()
    stem = PurePosixPath(path).stem
    return re.sub(r"[^a-zA-Z0-9-]", "-", stem.removeprefix("test_")).lower().strip("-") or "module"


def _section(path):
    """Classify a supported source path without inspecting its contents."""
    parts = PurePosixPath(path).parts
    if path.endswith(".py"):
        return "tests" if {"tests", "features"}.intersection(parts) else "modules"
    if path.endswith(".yml"):
        local = parts[1:] if _product(path) == "ci" else parts
        if len(local) == 3 and local[0] == "docs" and local[1] in ("requirements", "use-cases"):
            return local[1]
        if len(local) == 4 and local[:3] == ("docs", "requirements", "system"):
            return "requirements"
    if path.endswith(".md") or path in ("docs/api.yml", "ci/docs/api.yml"):
        return "architecture"
    return None


def _source_record(path, item):
    section = _section(path)
    filename = (
        PurePosixPath(path).name
        if section == "use-cases" or item.get("requirement_group")
        else _component(path, item) + ".yml"
        if section in ("modules", "tests")
        else "_catalog.yml"
    )
    return f"{_product(path)}/{section}/{filename}"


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
                description = ast.get_docstring(member) or ""
                record["symbols"].append(
                    {
                        "name": name,
                        "line": member.lineno,
                        "kind": "class" if isinstance(member, ast.ClassDef) else "function",
                        "summary": _summary(description),
                        "description": description,
                        "signature": (
                            member.name
                            + "("
                            + ast.unparse(member.args)
                            + ")"
                            + (" -> " + ast.unparse(member.returns) if member.returns else "")
                            if not isinstance(member, ast.ClassDef)
                            else member.name
                            + "("
                            + ", ".join(ast.unparse(base) for base in member.bases)
                            + ")"
                        ),
                    }
                )
                if isinstance(member, ast.ClassDef):
                    visit(member, name + ".")

    visit(tree)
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
            if match and getattr(node, "name", "").startswith("test_"):
                extra = {}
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
                _contract(record, match.group(1), "declared_test", node.lineno, **extra)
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
                record, node.args[1].value, "declared_test", node.lineno, case=node.args[0].value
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
    group_key = ("ci/" if source.startswith("ci/") else "", prefix)
    if group_key in groups:
        raise ValueError("Duplicate use-case group: " + source)
    groups.add(group_key)
    data = yaml.load(text, Loader=UniqueLoader)
    if not isinstance(data, dict) or set(data) != {"group", "description", "use_cases"}:
        raise ValueError("Invalid use-case group fields: " + source)

    def nonempty(value):
        return isinstance(value, str) and bool(value.strip())

    if not all(nonempty(data[key]) for key in ("group", "description")):
        raise ValueError("Use-case group needs a title and description: " + source)
    if not isinstance(data["use_cases"], list):
        raise ValueError("Use cases must be a list: " + source)
    record["summary"] = data["group"]
    record["description"] = data["description"]
    seen = set()
    for row in data["use_cases"]:
        if not isinstance(row, dict):
            raise ValueError("Invalid use-case fields: " + source)
        required = {"id", "title", "actor", "goal"}
        if "goal" in row:
            allowed = required | {"status"}
        else:
            # Read older consumer documents with step-based cases.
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


def _contract_path(source, identity):
    # Internal key; use-case references are emitted in their numbered group.
    return f"{_product(source)}/requirements/{identity}.yml"


def _requirement_yaml(record, text, groups):
    # Reuse the existing safe, duplicate-key rejecting YAML loader.
    from ..execution.yaml_loader import UniqueLoader

    data = yaml.load(text, Loader=UniqueLoader)
    stem = PurePosixPath(record["source"]).stem
    group = re.fullmatch(_SYS_GROUP, stem)
    system = stem == "system" or group is not None
    if PurePosixPath(record["source"]).parent.name == "system" and group is None:
        raise ValueError("Invalid system requirement group filename: " + record["source"])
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
        key = (_product(record["source"]), group[1])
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
        prefix = "sys" if system else stem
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
            if not isinstance(parent, str) or not (
                parent == "architecture" or re.fullmatch(r"sys-[0-9]{2,}", parent)
            ):
                raise ValueError("Invalid module requirement parent")
            if parent == "architecture" and not row.get("note"):
                raise ValueError("Architecture parent needs a note")
            parents = [] if parent == "architecture" else [parent]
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


def _entries(root):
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
        source = root / path
        if _section(path) is None or not source.is_file():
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
        if _section(path) != section:
            raise ValueError("Invalid relation source: " + relation + ": " + path)
        for identity in _relation_values(item, relation):
            if not re.fullmatch(_REQ_ID, identity) or (
                relation == "implements" and re.fullmatch(_UC_ID, identity)
            ):
                raise ValueError("Invalid " + relation + " target: " + identity)
            _contract(item, identity, role, 1)


def _compact_module(item):
    """Emit only navigation essentials; detailed contracts live in their own records.

    Implements context-04.
    Implements context-05.
    """
    result = {"source": item["source"], "purpose": item["summary"]}
    signatures = []
    for symbol in item["symbols"]:
        signature = symbol["signature"]
        name = symbol["name"]
        if "." in name:
            signature = name.rsplit(".", 1)[0] + "." + signature
        signatures.append(signature)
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
    declared = {test["source"] for test in item["declared_tests"]} - direct
    candidates = set(item["candidate_tests"]) - declared - direct
    dependencies = sorted(
        {
            link["target"] + ("::" + link["anchor"] if link["anchor"] else "")
            for link in item["links"]
            if link["role"] == "depends_on"
        }
    )
    users = sorted({link["source"] for link in item["backlinks"] if link["role"] == "depends_on"})
    for key, values in (
        ("interfaces", signatures),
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


def _read_records(root: Path) -> tuple[dict, dict]:
    """Read source files and collect their authored contracts."""
    paths = _entries(root)
    modules = defaultdict(list)
    test_names = defaultdict(list)
    for path in paths:
        if _section(path) in ("modules", "tests"):
            modules[_module_names(path)].append(path)
            if PurePosixPath(path).name.startswith("test_"):
                test_names[(_product(path), PurePosixPath(path).stem)].append(path)
    records = {}
    contracts = defaultdict(list)
    groups = set()
    for path in paths:
        section = _section(path)
        raw = (root / path).read_bytes()
        text = raw.decode("utf-8")
        item = {
            "source": path,
            "sha256": hashlib.sha256(raw).hexdigest(),
            "summary": "",
            "metadata": {},
            "symbols": [],
            "links": [],
            "backlinks": [],
            "contracts": [],
        }
        if section in ("modules", "tests"):
            _python(item, text)
            stem = PurePosixPath(path).stem
            if not stem.startswith("test_") and stem not in ("__init__", "conftest"):
                for candidate in test_names.get((_product(path), "test_" + stem), ()):
                    _relation(item, "test_candidate", candidate)
        elif section == "use-cases":
            _use_case_yaml(item, text, groups)
        elif section == "requirements":
            _requirement_yaml(item, text, groups)
        elif path.endswith(".yml"):
            item["summary"] = "Public API"
            item["metadata"] = {"kind": "api", "component": _product(path)}
        else:
            _markdown(item, text, modules)
        _metadata_links(item)
        _typed_contracts(item)
        if isinstance(item["metadata"].get("purpose"), str):
            item["summary"] = item["metadata"]["purpose"]
        for contract in item["contracts"]:
            key = _contract_path(path, contract["id"])
            contracts[key].append({"source": path, **contract})
            contract["record"] = key
        records[path] = item
    return records, contracts


def _validate_contracts(contracts: dict) -> None:
    """Reject invalid contract definitions and parent relationships."""
    for key, references in contracts.items():
        identity = references[0]["id"]
        if re.fullmatch(_REQ_ID, identity):
            definitions = [r for r in references if r["role"] == "definition"]
            if len(definitions) != 1:
                raise ValueError("Unknown or duplicate requirement: " + key)
            if re.fullmatch(_UC_ID, identity):
                if definitions[0]["kind"] != "use_case":
                    raise ValueError("Use-case parent must refer to a use case: " + key)
                if any(
                    r["role"] == "parent" and not r["child"].startswith("sys-") for r in references
                ):
                    raise ValueError("Use-case children must be system requirements")
            elif any(r["role"] == "parent" for r in references) and not identity.startswith("sys-"):
                raise ValueError("Module requirement parent must be a system requirement")


def _validate_software_links(records: dict) -> None:
    """Resolve declared software relationships against existing source symbols."""
    # Typed software links are distinct from general navigation metadata.
    for path, item in records.items():
        for role in ("tests", "depends_on"):
            if role not in item["metadata"]:
                continue
            if _section(path) != ("tests" if role == "tests" else "modules"):
                raise ValueError("Invalid relation source: " + role + ": " + path)
            values = _relation_values(item, role)
            for value in values:
                target, _, symbol = value.partition("::")
                if (
                    target not in records
                    or _section(target) != "modules"
                    or _product(target) != _product(path)
                    or target == path
                ):
                    raise ValueError("Invalid " + role + " target: " + value)
                if symbol and not any(
                    member["name"] == symbol for member in records[target]["symbols"]
                ):
                    raise ValueError("Invalid " + role + " symbol: " + value)
                _relation(item, role, target, anchor=symbol)


def _resolve_links(records: dict) -> tuple[dict, dict]:
    """Derive record paths and reverse links from validated references."""
    # Resolve links to functional records only after all definitions are known.
    record_paths = {path: _source_record(path, item) for path, item in records.items()}
    case_groups = {
        definition["record"]: record_paths[path]
        for path, item in records.items()
        if _section(path) == "use-cases"
        for definition in item["contracts"]
    }
    for path, item in records.items():
        for link in item["links"]:
            if link["target"] in records:
                target = link["target"]
                link["record"] = record_paths[target]
                records[target]["backlinks"].append(
                    {"source": path, "role": link["role"], "anchor": link["anchor"]}
                )
    return case_groups, record_paths


def _write_records(
    destination: Path, records: dict, contracts: dict, case_groups: dict, record_paths: dict
) -> dict:
    """Write component and contract records and collect their catalog entries."""
    sections = defaultdict(lambda: defaultdict(dict))
    grouped = defaultdict(list)
    grouped_requirements = set()

    def register(product, section, name, path, summary=""):
        sections[product][section][name] = {"name": name, "record": path, "summary": summary}

    for path, item in records.items():
        product = _product(path)
        section = _section(path)
        if section == "use-cases":
            cases = []
            for definition in item["contracts"]:
                refs = contracts[definition["record"]]
                cases.append(
                    {
                        "id": definition["id"],
                        "title": definition["title"],
                        "system_requirements": sorted(
                            r["child"] for r in refs if r["role"] == "parent"
                        ),
                        "declared_tests": [
                            {"source": r["source"], "line": r["line"]}
                            for r in refs
                            if r["role"] == "declared_test"
                        ],
                        "references": refs,
                    }
                )
            target = record_paths[path]
            _write(
                destination,
                target,
                {
                    "source": path,
                    "summary": item["summary"],
                    "description": item["description"],
                    "use_cases": cases,
                },
            )
            register(product, "use-cases", PurePosixPath(path).stem, target, item["summary"])
        elif section == "requirements" and item.get("requirement_group"):
            target = record_paths[path]
            definitions = [r for r in item["contracts"] if r["role"] == "definition"]
            grouped_requirements.update(r["record"] for r in definitions)
            _write(
                destination,
                target,
                {
                    "source": path,
                    "summary": item["summary"],
                    "description": item["description"],
                    "requirements": [{"id": r["id"], "record": r["record"]} for r in definitions],
                },
            )
            register(product, "requirements", PurePosixPath(path).stem, target, item["summary"])
        elif section in ("modules", "tests"):
            target = record_paths[path]
            # Derive explicit tests from the same declared contract, never from a
            # matching filename alone. Preserve the source/line identity.
            declared = {}
            for contract in item["contracts"]:
                if contract["role"] == "source_reference":
                    for test in contracts[contract["record"]]:
                        if test["role"] == "declared_test":
                            key = (test["source"], test["line"], contract["id"])
                            declared[key] = {
                                "source": test["source"],
                                "line": test["line"],
                                "requirement": contract["id"],
                            }
                contract["record"] = case_groups.get(contract["record"], contract["record"])
            item["declared_tests"] = [declared[key] for key in sorted(declared)]
            item["candidate_tests"] = sorted(
                {link["target"] for link in item["links"] if link["role"] == "test_candidate"}
            )
            grouped[target].append(item)
        elif section == "architecture":
            # Current authored documents are links, not individual mirror records.
            sections[product]["architecture"][path] = {
                "source": path,
                "summary": item["metadata"].get("purpose")
                or item.get("description")
                or item["summary"],
                "kind": item["metadata"].get("kind", "document"),
                "referenced_by": item["backlinks"],
            }
    for target, items in sorted(grouped.items()):
        product, section, filename = target.split("/")
        name = PurePosixPath(filename).stem
        files = [_compact_module(item) for item in items] if section == "modules" else items
        _write(destination, target, {"component": name, "files": files})
        register(product, section, name, target, items[0]["summary"])
    for key, references in sorted(contracts.items()):
        if key in case_groups:
            continue
        identity = references[0]["id"]
        _write(destination, key, {"id": identity, "references": references})
        definition = next((r for r in references if r["role"] == "definition"), {})
        if key not in grouped_requirements:
            register(
                key.split("/")[0],
                "requirements",
                identity,
                key,
                definition.get("text", "").split("\n", 1)[0][:120],
            )
    return sections


def _write_catalogs(destination: Path, sections: dict, records: dict) -> None:
    """Write section, product and root catalogs in deterministic order."""
    products = []
    for product in sorted({_product(path) for path in records}):
        section_links = {}
        for section in ("use-cases", "requirements", "architecture", "modules", "tests"):
            entries = sections[product][section]
            if not entries:
                continue
            catalog = f"{product}/{section}/_catalog.yml"
            items = [entries[name] for name in sorted(entries)]
            section_links[section] = {"record": catalog, "count": len(items)}
            if len(items) <= _PAGE_SIZE:
                _write(destination, catalog, {"section": section, "entries": items})
            else:
                pages = []
                for start in range(0, len(items), _PAGE_SIZE):
                    chunk = items[start : start + _PAGE_SIZE]
                    page = catalog.replace(
                        "_catalog.yml", f"_catalog-{start // _PAGE_SIZE + 1:04}.yml"
                    )
                    _write(destination, page, {"section": section, "entries": chunk})
                    pages.append(
                        {
                            "first": chunk[0].get("name", chunk[0].get("source")),
                            "last": chunk[-1].get("name", chunk[-1].get("source")),
                            "path": page,
                        }
                    )
                _write(destination, catalog, {"section": section, "pages": pages})
        product_catalog = f"{product}/_catalog.yml"
        _write(destination, product_catalog, {"product": product, "sections": section_links})
        products.append({"name": product, "record": product_catalog})
    _write(destination, "_catalog.yml", {"products": products})


def _build_index(root: Path, destination: Path, revision: str, state: str) -> int:
    records, contracts = _read_records(root)
    _validate_contracts(contracts)
    _validate_software_links(records)
    case_groups, record_paths = _resolve_links(records)
    sections = _write_records(destination, records, contracts, case_groups, record_paths)
    _write_catalogs(destination, sections, records)
    _write(
        destination,
        "_manifest.yml",
        {
            "schema_version": 3,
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
