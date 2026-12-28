"""
---
kind: implementation
component: context
purpose: >-
  Find Python, Markdown, Gherkin and requirement YAML files in a Git checkout.
  Read their names, descriptions and declared links, and check that referenced IDs and files exist.
  Do not import the Python files or write the index here.
context:
  architecture: ci/docs/architecture/publication.md
  requirements: ci/docs/design/context.yml
---
"""

import ast
import posixpath
import re
import subprocess
import tomllib
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from urllib.parse import unquote, urlsplit

import yaml

from .header import parse_header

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


def git_query(root, *args):
    """Run a Git command in the local checkout without contacting a remote."""
    return subprocess.check_output(["git", "-C", str(root), *args])


def short_summary(text):
    """Return the first nonempty line of text, shortened for the index."""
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


def _products(root, paths):
    """Read project names from pyproject.toml; use root if no name is declared."""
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


def _section(path, owner):
    """Choose an index section using the path relative to the owning Python project."""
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


@dataclass
class SourceRecord:
    """Information read from one file, before writing the navigation index."""

    source: str
    product: str
    section: str
    summary: str = ""
    description: str = ""
    metadata: dict = field(default_factory=dict)
    symbols: list[dict] = field(default_factory=list)
    test_cases: list[dict] = field(default_factory=list)
    links: list[dict] = field(default_factory=list)
    backlinks: list[dict] = field(default_factory=list)
    contracts: list[dict] = field(default_factory=list)

    def add_link(self, role: str, target: str, *, anchor: str = "") -> None:
        """Record a link to a source file."""
        if target:
            self.links.append({"role": role, "target": target, "anchor": anchor})

    def add_contract(self, identity: str, role: str, line: int, **extra) -> None:
        """Record a requirement definition or reference at its source line."""
        if re.fullmatch(_ID, identity):
            self.contracts.append({"id": identity, "role": role, "line": line, **extra})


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


def _metadata_links(record: SourceRecord):
    header = record.metadata
    context = header.get("context", {})
    if not isinstance(context, dict):
        raise ValueError("context must be a mapping: " + record.source)
    for key, value in context.items():
        if isinstance(value, str):
            target = _relative(record.source, value, repository_relative=True)
            if target:
                record.add_link("context:" + str(key), target[0], anchor=target[1])
    for key in ("catalog", "subject"):
        value = header.get(key)
        values = value if key == "subject" and isinstance(value, list) else [value]
        for entry in values:
            if isinstance(entry, str):
                path, _, symbol = entry.partition("::")
                if "/" in path or path.endswith((".py", ".md", ".yml", ".yaml")):
                    target = _relative(record.source, path, repository_relative=True)
                    if target:
                        record.add_link(key, target[0], anchor=symbol or target[1])


def _test_functions(tree, prefix=""):
    """Find pytest test functions by reading their Python syntax tree."""
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.name.startswith("test_"):
                yield prefix + node.name, node
        elif isinstance(node, ast.ClassDef) and node.name.startswith("Test"):
            yield from _test_functions(node, prefix + node.name + ".")


def split_test_intent(doc: str) -> tuple[tuple[str, ...], str]:
    """Read the explicit requirement prefix and remaining test description.

    Only a comma-separated ID list followed by a colon and space is a
    requirement reference. An ordinary description is returned unchanged.
    Use the same rule for source navigation and native pytest reports.
    """
    match = _TEST_ID.match(doc)
    if match is None:
        return (), doc
    return tuple(sorted(set(match.group(1).split(", ")))), doc[match.end() :]


def _pytest_cases(record: SourceRecord, tree):
    """Record the test name, source line and short description."""
    names = {}
    calls = {}
    for name, node in _test_functions(tree):
        doc = ast.get_docstring(node) or ""
        _, purpose = split_test_intent(doc)
        case = {"name": name, "line": node.lineno, "purpose": short_summary(purpose) or None}
        if any(
            ast.unparse(decorator).startswith(("pytest.mark.parametrize(", "parametrize("))
            for decorator in node.decorator_list
        ):
            case["parametrized"] = True
        record.test_cases.append(case)
        names[node] = name
        for child in ast.walk(node):
            if isinstance(child, ast.Call):
                calls[child] = name
    return names, calls


def _feature(record: SourceRecord, text):
    """Read feature and scenario names and their @verifies tags from Gherkin files."""
    record.description = record.summary = PurePosixPath(record.source).stem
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
            record.description = record.summary = content.partition(":")[2].strip()
        match = re.fullmatch(
            r"(Scenario Outline|Scenario Template|Scenario|Example):\s*(.+)", content
        )
        if match:
            case = {"name": match[2], "line": line, "purpose": match[2]}
            if match[1] in ("Scenario Outline", "Scenario Template"):
                case["parametrized"] = True
            record.test_cases.append(case)
            for identity in sorted(set(pending)):
                record.add_contract(identity, "declared_test", line, symbol=case["name"])
        elif pending:
            raise ValueError("Requirement tags must precede a scenario: " + record.source)
        pending = []
    if pending:
        raise ValueError("Requirement tags without a scenario: " + record.source)


class PythonSource:
    """Read symbols and requirement links from one Python file without importing it."""

    def __init__(self, record: SourceRecord, text: str) -> None:
        self.record = record
        self.tree = ast.parse(text, filename=record.source)
        self.names: dict[ast.AST, str] = {}

    def index(self) -> None:
        """Fill the source record with metadata, symbols, and requirement links."""
        record = self.record
        doc = ast.get_docstring(self.tree) or ""
        record.metadata = parse_header(doc)
        record.description = record.metadata.get("purpose", doc)
        record.summary = short_summary(record.description)
        self._collect_symbols(self.tree)
        self._index_contracts()

    def _collect_symbols(self, node: ast.AST, prefix: str = "", public: bool = True) -> None:
        """Keep the full class or function name, even for private implementations."""
        for member in ast.iter_child_nodes(node):
            if isinstance(member, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                name = prefix + member.name
                self.names[member] = name
                visible = (
                    public
                    and isinstance(node, (ast.Module, ast.ClassDef))
                    and not member.name.startswith("_")
                )
                if visible:
                    self.record.symbols.append({"name": name, "line": member.lineno})
                self._collect_symbols(member, name + ".", visible)
            else:
                self._collect_symbols(member, prefix, False)

    def _index_contracts(self) -> None:
        record = self.record
        names, calls = _pytest_cases(record, self.tree) if record.section == "tests" else ({}, {})
        # Read requirement IDs from docstrings, including private functions.
        # Ignore ordinary string literals that happen to contain an ID.
        for node in ast.walk(self.tree):
            if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                doc = ast.get_docstring(node) or ""
                for identity in sorted(set(_NEED.findall(doc) + _IMPLEMENTS.findall(doc))):
                    record.add_contract(
                        identity,
                        "source_reference",
                        getattr(node, "lineno", 1),
                        symbol=self.names.get(node, ""),
                    )
                identities, _ = split_test_intent(doc)
                if identities and node in names:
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
                    for identity in identities:
                        record.add_contract(identity, "declared_test", node.lineno, **extra)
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
                record.add_contract(
                    node.args[1].value,
                    "declared_test",
                    node.lineno,
                    case=node.args[0].value,
                    symbol=calls.get(node, ""),
                )


def _markdown(record: SourceRecord, text, modules):
    profile = "change_request" if "/changes/CR-" in record.source else "markdown"
    record.metadata = parse_header(text, profile=profile) if text.startswith("---\n") else {}
    record.summary = next(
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
    record.description = "\n".join(intro)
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
                    record.add_contract(
                        definition,
                        "definition",
                        line_no,
                        kind="requirement" if directive.startswith("{req}") else "design",
                    )
                if line.startswith(":satisfies:"):
                    for identity in line.split(":", 2)[2].split(","):
                        record.add_contract(
                            identity.strip(), "satisfies", line_no, design=definition
                        )
            continue
        heading = re.fullmatch(r"#{2,6}\s+((?:REQ|DES)_[A-Z0-9_]+)\s*", line)
        if line.startswith("#"):
            native_design = ""
        if heading:
            identity = heading.group(1)
            kind = "requirement" if identity.startswith("REQ_") else "design"
            record.add_contract(identity, "definition", line_no, kind=kind)
            if kind == "design":
                native_design = identity
        if line.startswith("::: "):
            name = line[4:].strip()
            for target in modules.get(name, ()):
                record.add_link("api_reference", target)
        for value in _LINK.findall(line):
            target = _relative(record.source, value)
            if target:
                record.add_link("markdown_link", target[0], anchor=target[1])
                if native_design and re.fullmatch(r"req_[a-z0-9_]+", target[1]):
                    record.add_contract(
                        target[1].upper(), "satisfies", line_no, design=native_design
                    )


def _use_case_yaml(record: SourceRecord, text, groups):
    from ..execution.yaml_loader import UniqueLoader

    source = record.source
    match = re.fullmatch(_UC_GROUP, PurePosixPath(source).stem)
    if not match:
        raise ValueError("Invalid use-case group filename: " + source)
    prefix = match.group(1)
    group_key = (record.product, prefix)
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
    record.summary = data["group"]
    record.description = data.get("description", "")
    seen = set()
    for row in data["use_cases"]:
        if not isinstance(row, dict):
            raise ValueError("Invalid use-case fields: " + source)
        required = {"id", "title", "actor", "goal"}
        if "goal" in row:
            allowed = required | {"status"}
        else:
            # A use case can list steps and alternative outcomes instead of a goal.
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
        record.add_contract(
            identity,
            "definition",
            1,
            kind="use_case",
            **{k: v for k, v in row.items() if k != "id"},
        )


def _requirement_yaml(record: SourceRecord, text, groups):
    # Use the same YAML loader as job files so duplicate keys are rejected.
    from ..execution.yaml_loader import UniqueLoader

    data = yaml.load(text, Loader=UniqueLoader)
    stem = PurePosixPath(record.source).stem
    group = re.fullmatch(_SYS_GROUP, stem)
    system = stem == "system" or group is not None
    if PurePosixPath(record.source).parent.name == "design" and system:
        raise ValueError("System requirements belong in docs/requirements/")
    if group:
        expected = {"group", "description", "requirements"}
    elif system:
        expected = {"requirements"}
    else:
        expected = {"component", "requirements"}
    if not isinstance(data, dict) or set(data) != expected:
        raise ValueError("Invalid requirements file: " + record.source)
    if not system and data["component"] != stem:
        raise ValueError("Requirement component must match file name")
    rows = data["requirements"]
    if not isinstance(rows, list) or not rows:
        raise ValueError("Requirements must be a nonempty list")
    if group:
        key = (record.product, group[1])
        if key in groups:
            raise ValueError("Duplicate system requirement group: " + record.source)
        groups.add(key)
        if not all(
            isinstance(data[field], str) and data[field].strip()
            for field in ("group", "description")
        ):
            raise ValueError("System requirement group needs a title and description")
        record.summary = data["group"]
        record.description = data["description"]
    else:
        record.summary = "System requirements" if system else f"Requirements for {stem}"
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
        record.add_contract(
            identity,
            "definition",
            1,
            kind="requirement",
            **{k: v for k, v in row.items() if k != "id"},
        )
        for value in parents:
            record.add_contract(value, "parent", 1, child=identity)


def _module_names(path):
    parts = list(PurePosixPath(path).with_suffix("").parts)
    if parts[0] == "src":
        parts = parts[1:]
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def _visible_paths(root):
    paths = git_query(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard")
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


def _records(root, paths, products) -> dict[str, SourceRecord]:
    """Choose the product and section once for each source file."""
    result = {}
    for path in paths:
        source = root / path
        owner = _owner(path, products)
        section = _section(path, owner)
        if section is None or not source.is_file():
            continue
        if source.resolve() != source.absolute():
            raise ValueError("Symlink in context input: " + path)
        result[path] = SourceRecord(path, products[owner], section)
    return result


def _relation_values(item: SourceRecord, role):
    value = item.metadata[role]
    values = value if isinstance(value, list) else [value]
    if (
        not values
        or any(not isinstance(v, str) or not v.strip() for v in values)
        or len(set(values)) != len(values)
    ):
        raise ValueError("Invalid " + role + " relation: " + item.source)
    return values


def _typed_contracts(item: SourceRecord):
    for relation, role, section in (
        ("implements", "source_reference", "modules"),
        ("verifies", "declared_test", "tests"),
    ):
        if relation not in item.metadata:
            continue
        path = item.source
        if item.section != section:
            raise ValueError("Invalid relation source: " + relation + ": " + path)
        for identity in _relation_values(item, relation):
            if not re.fullmatch(_REQ_ID, identity) or (
                relation == "implements" and re.fullmatch(_UC_ID, identity)
            ):
                raise ValueError("Invalid " + relation + " target: " + identity)
            item.add_contract(identity, role, 1)


def _validate_contracts(contracts: dict) -> None:
    """Check for unknown or duplicate IDs and invalid requirement parents."""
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


def _validate_software_links(records: dict[str, SourceRecord]) -> None:
    """Check that tests and depends_on entries refer to existing files and public names."""
    # These links must point to code in the same project, unlike general document links.
    for path, item in records.items():
        for role in ("tests", "depends_on"):
            if role not in item.metadata:
                continue
            if item.section != ("tests" if role == "tests" else "modules"):
                raise ValueError("Invalid relation source: " + role + ": " + path)
            values = _relation_values(item, role)
            for value in values:
                target, _, symbol = value.partition("::")
                if (
                    target not in records
                    or records[target].section != "modules"
                    or records[target].product != item.product
                    or target == path
                ):
                    raise ValueError("Invalid " + role + " target: " + value)
                if symbol and not any(
                    member["name"] == symbol for member in records[target].symbols
                ):
                    raise ValueError("Invalid " + role + " symbol: " + value)
                item.add_link(role, target, anchor=symbol)


def _resolve_links(records: dict[str, SourceRecord]) -> None:
    """For each link, add a backlink to the referenced file."""
    for path, item in records.items():
        for link in item.links:
            if link["target"] in records:
                records[link["target"]].backlinks.append(
                    {"source": path, "role": link["role"], "anchor": link["anchor"]}
                )


class SourceCatalog:
    """The files, projects and requirement links read from one Git working tree."""

    def __init__(self, root: Path) -> None:
        """Read and validate the source files.

        Implements context-02.
        Implements context-05.
        """
        self.root = root
        paths = _visible_paths(root)
        self.products = _products(root, paths)
        self.records = _records(root, paths, self.products)
        self.contracts: dict[tuple[str, str], list[dict]] = defaultdict(list)
        self._read()
        _validate_contracts(self.contracts)
        _validate_software_links(self.records)
        _resolve_links(self.records)

    def _read(self) -> None:
        modules = defaultdict(list)
        test_names = defaultdict(list)
        for path, item in self.records.items():
            if item.section in ("modules", "tests"):
                modules[_module_names(path)].append(path)
                if PurePosixPath(path).name.startswith("test_"):
                    test_names[(item.product, PurePosixPath(path).stem)].append(path)
        groups = set()
        for path, item in self.records.items():
            text = (self.root / path).read_text(encoding="utf-8")
            self._read_file(item, text, modules, test_names, groups)
            for contract in item.contracts:
                key = (item.product, contract["id"])
                self.contracts[key].append({"source": path, **contract})
                contract["key"] = key

    @staticmethod
    def _read_file(item: SourceRecord, text: str, modules, test_names, groups) -> None:
        path = item.source
        if path.endswith(".feature"):
            _feature(item, text)
        elif item.section in ("modules", "tests"):
            PythonSource(item, text).index()
            stem = PurePosixPath(path).stem
            if not stem.startswith("test_") and stem not in ("__init__", "conftest"):
                for candidate in test_names.get((item.product, "test_" + stem), ()):
                    item.add_link("test_candidate", candidate)
        elif item.section == "use-cases":
            _use_case_yaml(item, text, groups)
        elif item.section == "requirements":
            _requirement_yaml(item, text, groups)
        elif path.endswith(".yml"):
            item.summary = "Public API"
            item.metadata = {"kind": "api", "component": item.product}
        else:
            _markdown(item, text, modules)
        _metadata_links(item)
        _typed_contracts(item)
        if isinstance(item.metadata.get("purpose"), str):
            item.summary = item.metadata["purpose"]


def contract_section(identity: str) -> str | None:
    """Choose requirements.yml or module_requirements.yml; use cases are handled separately."""
    if re.fullmatch(_UC_ID, identity):
        return None
    if re.fullmatch(_SYS_ID, identity) or identity.startswith("REQ_"):
        return "requirements"
    return "module_requirements"
