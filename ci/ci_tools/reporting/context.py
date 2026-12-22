"""Generate scoped navigation from authored Python and Markdown without imports."""

import argparse
import ast
from collections import defaultdict
import hashlib
import json
from pathlib import Path, PurePosixPath
import posixpath
import re
import shutil
import subprocess
import tempfile
from time import perf_counter
from urllib.parse import unquote, urlsplit

import yaml


_PAGE_SIZE = 100
_ID = r"[A-Za-z][A-Za-z0-9_-]*"
_NEED = re.compile(r":need:" + chr(96) + "(" + _ID + ")" + chr(96))
_LINK = re.compile(r"\[[^\]]+\]\(([^)\s]+)\)")
_FENCE = re.compile(r"^\s*(" + chr(96) + r"{3,}|~{3,})(.*)$")
_GENERATOR = "ci-context"


def _git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args])


def _write(root, path, value):
    target = root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(yaml.safe_dump(value, allow_unicode=True, sort_keys=False), encoding="utf-8")


def _header(text):
    lines = text.splitlines()
    markers = [i for i, line in enumerate(lines) if line == "---"]
    if len(markers) < 2:
        return {}
    raw = "\n".join(lines[markers[0] + 1:markers[1]])
    if not re.search(r"^(kind|component|purpose|context|subject|catalog):", raw, re.M):
        return {}
    data = yaml.safe_load(raw)
    if not isinstance(data, dict):
        raise ValueError("Invalid context header")
    return {key: data[key] for key in ("kind", "component", "catalog", "purpose",
            "subject", "context", "scope") if key in data}


def _summary(text):
    return next((line.strip()[:240] for line in text.splitlines()
                 if line.strip() and line.strip() != "---"), "")


def _record(path):
    return "tree/" + path + ".yml"


def _catalog(path):
    return "tree/" + path + "/catalog.yml" if path else "catalog.yml"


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
    target = posixpath.normpath(target if repository_relative else
                               posixpath.join(posixpath.dirname(source), target))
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
        if isinstance(value, str):
            path, _, symbol = value.partition("::")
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
    record["metadata"] = _header(doc)
    record["summary"] = _summary(doc)
    record["description"] = doc.split("\n---\n", 1)[0].strip()

    def visit(node, prefix=""):
        for member in node.body:
            if isinstance(member, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                name = prefix + member.name
                if member.name.startswith("_"):
                    continue
                description = ast.get_docstring(member) or ""
                record["symbols"].append({"name": name, "line": member.lineno,
                    "kind": "class" if isinstance(member, ast.ClassDef) else "function",
                    "summary": _summary(description), "description": description,
                    "signature": (member.name + "(" + ast.unparse(member.args) + ")" +
                                  (" -> " + ast.unparse(member.returns) if member.returns else "")
                                  if not isinstance(member, ast.ClassDef) else
                                  member.name + "(" + ", ".join(ast.unparse(base) for base in member.bases) + ")")})
                if isinstance(member, ast.ClassDef):
                    visit(member, name + ".")

    visit(tree)
    # Read contract references only from authored docstrings, including private
    # constructors; never infer a contract from an arbitrary string constant.
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            for identity in _NEED.findall(ast.get_docstring(node) or ""):
                _contract(record, identity, "source_reference", getattr(node, "lineno", 1),
                          symbol=getattr(node, "name", ""))
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "record_case":
            if len(node.args) >= 2 and all(isinstance(arg, ast.Constant) and
                    isinstance(arg.value, str) for arg in node.args[:2]):
                _contract(record, node.args[1].value, "declared_test", node.lineno,
                          case=node.args[0].value)


def _markdown(record, text, modules):
    record["metadata"] = _header(text) if text.startswith("---\n") else {}
    record["summary"] = next((line[2:].strip()[:240] for line in text.splitlines()
                              if line.startswith("# ")), "")
    body = text.splitlines()
    if body and body[0] == "---":
        body = body[body.index("---", 1) + 1:]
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
                    _contract(record, definition, "definition", line_no,
                              kind="requirement" if directive.startswith("{req}") else "design")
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
        if not parts or any(part.startswith(".") or part in ("build", "dist", "__pycache__")
                            for part in parts):
            continue
        source = root / path
        if source.suffix not in (".py", ".md") or not source.is_file():
            continue
        if source.resolve() != source.absolute():
            raise ValueError("Symlink in context input: " + path)
        result.append(path)
    return result


def _build_tree(root, destination, revision, state):
    paths = _entries(root)
    modules = defaultdict(list)
    test_names = defaultdict(list)
    for path in paths:
        if path.endswith(".py"):
            modules[_module_names(path)].append(path)
            if PurePosixPath(path).name.startswith("test_"):
                test_names[PurePosixPath(path).stem].append(path)
    records = {}
    contracts = defaultdict(list)
    for path in paths:
        raw = (root / path).read_bytes()
        text = raw.decode("utf-8")
        item = {"source": path, "sha256": hashlib.sha256(raw).hexdigest(),
                "summary": "", "metadata": {}, "symbols": [], "links": [],
                "backlinks": [], "contracts": []}
        if path.endswith(".py"):
            _python(item, text)
            stem = PurePosixPath(path).stem
            if not stem.startswith("test_") and stem not in ("__init__", "conftest"):
                for candidate in test_names.get("test_" + stem, ()):
                    _relation(item, "test_candidate", candidate)
        else:
            _markdown(item, text, modules)
            item["document"] = "docs/" + path
            copy = destination / item["document"]
            copy.parent.mkdir(parents=True, exist_ok=True)
            copy.write_bytes(raw)
        _metadata_links(item)
        if isinstance(item["metadata"].get("purpose"), str):
            item["summary"] = item["metadata"]["purpose"]
        for contract in item["contracts"]:
            contracts[contract["id"]].append({"source": path, **contract})
            contract["record"] = "contracts/" + contract["id"] + ".yml"
        records[path] = item
    for path, item in records.items():
        for link in item["links"]:
            if link["target"] in records:
                link["record"] = _record(link["target"])
                link["summary"] = records[link["target"]]["summary"]
                records[link["target"]]["backlinks"].append({
                    "source": path, "record": _record(path), "role": link["role"],
                    "anchor": link["anchor"]})
    directories = defaultdict(dict)
    directories[""]
    for path, item in records.items():
        _write(destination, _record(path), item)
        parent = posixpath.dirname(path)
        directories[parent][posixpath.basename(path)] = {
            "name": posixpath.basename(path), "record": _record(path),
            "summary": item["summary"], "source": path}
        while parent:
            upper = posixpath.dirname(parent)
            directories[upper][posixpath.basename(parent)] = {
                "name": posixpath.basename(parent) + "/", "catalog": _catalog(parent)}
            parent = upper
    for directory in sorted(directories, key=lambda value: value.count("/") + bool(value), reverse=True):
        if not directory:
            continue
        package = records.get(directory + "/__init__.py") or records.get(directory + "/README.md")
        parent = directories[posixpath.dirname(directory)][posixpath.basename(directory)]
        if package and (package.get("description") or package["summary"]):
            parent["summary"] = package.get("description") or package["summary"]
        else:
            parent["contents"] = [entry["name"] + (": " + entry["summary"] if entry.get("summary") else "")
                                  for entry in list(directories[directory].values())[:12]]
    for directory, entries in sorted(directories.items()):
        catalog = _catalog(directory)
        items = [entries[name] for name in sorted(entries)]
        if len(items) <= _PAGE_SIZE:
            _write(destination, catalog, {"directory": directory, "entries": items})
        else:
            pages = []
            for start in range(0, len(items), _PAGE_SIZE):
                chunk = items[start:start + _PAGE_SIZE]
                page = catalog.replace("catalog.yml", f"catalog-{start // _PAGE_SIZE + 1:04}.yml")
                _write(destination, page, {"directory": directory, "entries": chunk})
                pages.append({"first": chunk[0]["name"], "last": chunk[-1]["name"], "path": page})
            _write(destination, catalog, {"directory": directory, "pages": pages})
    for identity, references in sorted(contracts.items()):
        _write(destination, "contracts/" + identity + ".yml",
               {"id": identity, "references": references})
    (destination / "README.md").write_text(
        "# Repository navigation\n\n"
        "This generated branch is an index, not a replacement for source documentation.\n\n"
        "Start with [catalog.yml](catalog.yml): choose an entry by its authored description "
        "or listed contents. Each catalog links to narrower catalogs and source records. "
        "Python records contain authored docstrings and signatures; Markdown records contain "
        "an introduction and links. Read the original source for implementation details "
        "or complete documentation. Contract records connect requirements, design, code and tests.\n\n"
        "Use [manifest.yml](manifest.yml) to locate the exact source revision. "
        "The docs directory contains unchanged Markdown copies for convenience.\n", encoding="utf-8")
    _write(destination, "manifest.yml", {"schema_version": 1, "generator": _GENERATOR,
           "source_revision": revision, "source_state": state, "entry": "catalog.yml",
           "source_records": "tree/<source-path>.yml", "contract_records": "contracts/<ID>.yml",
           "source_files": len(records), "contract_ids": len(contracts)})
    return len(records)


def generate(root: Path) -> dict:
    """Replace only generated context output after a complete source scan."""
    root = root.resolve()
    if Path(_git(root, "rev-parse", "--show-toplevel").decode().strip()).resolve() != root:
        raise ValueError("--root must be the Git working tree root")
    start = perf_counter()
    revision = _git(root, "rev-parse", "HEAD").decode().strip()
    state = "dirty" if _git(root, "status", "--porcelain", "--untracked-files=normal").strip() else "clean"
    build = root / "build"
    output = build / "context"
    if build.is_symlink() or output.is_symlink():
        raise ValueError("Context output must not be a symlink")
    build.mkdir(exist_ok=True)
    if output.exists():
        manifest = output / "manifest.yml"
        if not manifest.is_file() or yaml.safe_load(manifest.read_text(encoding="utf-8")).get("generator") != _GENERATOR:
            raise ValueError("Refusing to overwrite an unrelated context directory")
    with tempfile.TemporaryDirectory(prefix="context-", dir=build) as temp:
        staging = Path(temp) / "generated"
        count = _build_tree(root, staging, revision, state)
        generated = [p for p in staging.rglob("*") if p.is_file()]
        size = sum(p.stat().st_size for p in generated)
        if output.exists():
            shutil.rmtree(output)
        staging.rename(output)
    return {"output": str(output), "source_files": count, "generated_files": len(generated),
            "bytes": size, "duration_s": round(perf_counter() - start, 6)}


def context_cli(argv: list[str]) -> int:
    """Generate the local navigation tree and print only compact measurements."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    args = parser.parse_args(argv)
    print(json.dumps(generate(args.root), indent=2))
    return 0
