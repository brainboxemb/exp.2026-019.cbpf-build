"""Assemble bounded generated snapshot content, independently of transport.

---
kind: implementation
component: snapshot-content
purpose: "Assemble bounded generated snapshot content, independently of transport."
context:
  architecture: ci/docs/architecture/publication.md
---
"""

import html
import json
import re
import shutil
from pathlib import Path, PurePosixPath

from .publication import _safe_file, read_evidence
from ..planning.publication import Publication
from ..planning.run_record import timestamp
from ..reporting.artifacts import fingerprint


def _write_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def _read_json(path: Path) -> dict:
    if path.is_symlink() or not path.is_file():
        raise ValueError("Missing or unsafe snapshot metadata")
    result = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(result, dict):
        raise ValueError("Invalid snapshot metadata")
    return result


def _directory(root: Path, relative: str) -> Path:
    """Never traverse an existing symlink inside a generated snapshot."""
    path = root
    for part in PurePosixPath(relative).parts:
        path = path / part
        if path.is_symlink() or (path.exists() and not path.is_dir()):
            raise ValueError("Unsafe snapshot destination")
    return path


def _current_order(manifest: dict) -> tuple[int, int]:
    order = manifest["run_number"], manifest["attempt"]
    if any(type(n) is not int or n < 1 for n in order):
        raise ValueError("Invalid snapshot producer order")
    return order


def _replace(destination: Path, staged: Path, manifest: dict) -> None:
    """Replace one directory; never replace newer output with an older run."""
    if destination.exists():
        existing = _read_json(destination / "manifest.json")
        if _current_order(existing) > _current_order(manifest):
            raise ValueError("Cannot replace a newer snapshot")
        shutil.rmtree(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(staged, destination)


def _assert_public(staged: Path, request: Publication) -> dict:
    manifest = _read_json(staged / "manifest.json")
    if (manifest["environment"] != request.environment or manifest["profile"] != request.profile
            or manifest["pr"] != request.pr):
        raise ValueError("Staged destination mismatch")
    _current_order(manifest)
    generated = {"index.html", "manifest.json", "tests/index.html", "reports/index.html"}
    actual = {}
    seen = set()
    for path in staged.rglob("*"):
        relative = path.relative_to(staged)
        if path.is_symlink() or any(p.casefold() == ".git" for p in relative.parts):
            raise ValueError("Unsafe path in staged publication")
        if path.is_file():
            name = relative.as_posix()
            seen.add(name)
            if name in generated:
                continue
            if (not name.startswith(("documentation/", "downloads/"))
                    or (name.startswith("documentation/") and "documentation" not in request.groups)
                    or (name.startswith("downloads/") and "products" not in request.groups)):
                raise ValueError("Unexpected staged file")
            actual[name] = fingerprint(path)
    if not generated <= seen or actual != manifest["files"]:
        raise ValueError("Staged content checksum or inventory mismatch")
    if "documentation" in request.groups and "documentation/index.html" not in actual:
        raise ValueError("Missing staged documentation")
    if "products" in request.groups and (
        len([p for p in actual if p.startswith("downloads/")]) != 2 or
        {str(PurePosixPath(p).parent) for p in actual if p.startswith("downloads/")}
        != {"downloads/ci", "downloads/library"}
    ):
        raise ValueError("Missing staged wheels")
    return manifest


def pages_index(root: Path) -> None:
    """Regenerate the small overview from the current snapshot only."""
    destinations = [name for name in ("main", "dev")
                    if (_directory(root, name) / "manifest.json").is_file()]
    test = _directory(root, "test")
    if test.is_dir():
        destinations.extend(f"test/{p.name}" for p in sorted(test.iterdir())
                            if re.fullmatch(r"pr-[1-9][0-9]*", p.name)
                            and (_directory(root, f"test/{p.name}") / "manifest.json").is_file())
    links = "".join(f'<li><a href="{html.escape(name)}/">{html.escape(name)}</a></li>'
                    for name in destinations)
    index = root / "index.html"
    if index.is_symlink():
        raise ValueError("Unsafe Pages index")
    index.write_text(
        '<!doctype html><meta charset="utf-8"><title>CI publications</title>'
        f'<h1>CI publications</h1><ul>{links}</ul>', encoding="utf-8")


def apply_pages(root: Path, staged: Path, request: Publication) -> None:
    """Update one environment/PR and preserve all other published content."""
    manifest = _assert_public(staged, request)
    _replace(_directory(root, request.directory), staged, manifest)
    pages_index(root)


def remove_preview(root: Path, pr: int) -> bool:
    """Remove only the specified TEST directory; caller verifies PR is closed."""
    directory = _directory(root, Publication("test", "report", pr).directory)
    if not directory.exists():
        return False
    shutil.rmtree(directory)
    pages_index(root)
    return True


def apply_build_output(root: Path, source: Path, record: dict) -> None:
    """Replace the entire target with one attempt; refuse older or mixed output.

    Implements hosted-publication-01.
    """
    from ..planning.storage import is_build_branch

    if not is_build_branch(record["target"]):
        raise ValueError("Invalid build target")
    _current_order(record)
    previous = root / "record.json"
    if previous.exists():
        old = _read_json(previous)
        if any(old.get(k) != record[k] for k in ("repository", "target")):
            raise ValueError("Build target identity mismatch")
        if _current_order(old) > _current_order(record):
            raise ValueError("Cannot replace a newer snapshot")
        if _current_order(old) == _current_order(record):
            if any(old.get(k) != record[k] for k in ("run_id", "head_sha", "conclusion")):
                raise ValueError("Build attempt identity mismatch")
            if old.get("output_evidence") == "verified" and record["output_evidence"] != "verified":
                detail = "; ".join(record.get("output_errors", []))
                raise ValueError("Cannot erase verified output with incomplete recovery" +
                                 (f": {detail}" if detail else ""))
    for path in root.iterdir():
        if path.name == ".git":
            continue
        if path.is_dir() and not path.is_symlink():
            shutil.rmtree(path)
        else:
            path.unlink()
    for path in sorted(source.rglob("*")):
        name = path.relative_to(source).as_posix()
        if path.is_symlink() or any(p.casefold() == ".git" for p in path.relative_to(source).parts):
            raise ValueError("Unsafe build output")
        if path.is_file():
            if name == "record.json":
                raise ValueError("Reserved build record path")
            target = root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, target)
    _write_json(root / "record.json", record)


def apply_context(root: Path, source: Path, *, repository: str, branch: str,
                  revision: str, run: int, attempt: int, run_number: int,
                  source_branch: str | None = None, pr: int | None = None) -> None:
    """Replace one documentation ref using verified context bytes, without HTML."""
    import yaml

    if pr is None:
        if branch not in ("main", "dev") or source_branch not in (None, branch):
            raise ValueError("Invalid documentation branch")
        source_branch = branch
    elif (type(pr) is not int or pr < 1 or branch != f"pr-{pr}"
          or not source_branch or source_branch == "commands"):
        raise ValueError("Invalid PR documentation identity")
    manifest = _read_json(source / "manifest.json")
    name, evidence, metadata = read_evidence(source)
    native = name == "job.json"
    expected = {"repository": repository, "revision": revision, "source_state": "clean",
                "run_id": str(run), "run_attempt": str(attempt), "ref": f"refs/heads/{source_branch}"}
    if (manifest["schema_version"] != (2 if native else 1) or manifest["producer"] != metadata
            or manifest["passed"] is not True or evidence["passed"] is not True
            or metadata.get("event") not in ("push", "workflow_dispatch")
            or (pr is not None and (not native or metadata.get("event") != "workflow_dispatch"
                                    or type(metadata.get("pr")) is not int or metadata["pr"] != pr))
            or any(metadata.get(key) != value for key, value in expected.items())
            or fingerprint(_safe_file(source, name)) != manifest["files"][name]):
        raise ValueError("Context producer mismatch")
    inventory = manifest["context_files"]
    manifest_name = "_manifest.yml" if "context/_manifest.yml" in inventory else "manifest.yml"
    catalog_name = "_catalog.yml" if manifest_name.startswith("_") else "catalog.yml"
    if not {f"context/{manifest_name}", f"context/{catalog_name}"} <= set(inventory):
        raise ValueError("Incomplete context inventory")
    context = yaml.safe_load(_safe_file(source, f"context/{manifest_name}").read_text(encoding="utf-8"))
    if (not isinstance(context, dict) or context.get("generator") != "ci-context"
            or context.get("schema_version") not in (1, 2, 3) or context.get("source_revision") != revision
            or context.get("source_state") != "clean" or context.get("entry") != catalog_name
            or (context["schema_version"] == 3) != manifest_name.startswith("_")):
        raise ValueError("Context source identity mismatch")
    actual = {}
    for path in (source / "context").rglob("*"):
        if path.is_symlink():
            raise ValueError("Unsafe context file")
        if path.is_file():
            name = path.relative_to(source).as_posix()
            relative = path.relative_to(source / "context")
            if context["schema_version"] == 1:
                allowed = (relative.as_posix() in ("manifest.yml", "catalog.yml", "README.md")
                           or (relative.parts[0] in ("tree", "contracts") and path.suffix == ".yml")
                           or (relative.parts[0] == "docs" and path.suffix == ".md"))
            else:
                parts = relative.parts
                allowed = (relative.as_posix() in (manifest_name, catalog_name)
                           or (parts[0] in ("ci", "consumer") and (
                               (len(parts) == 2 and parts[1] == catalog_name)
                               or (len(parts) == 3 and parts[1] in (
                                   "modules", "tests", "architecture", "requirements", "use-cases")
                                   and path.suffix == ".yml"))))
            if not allowed:
                raise ValueError("Unexpected context file")
            actual[name] = fingerprint(path)
    if actual != inventory:
        raise ValueError("Context inventory or checksum mismatch")
    publication = {"repository": repository, "branch": branch, "revision": revision,
                   "run_id": run, "attempt": attempt, "run_number": run_number}
    if pr is not None:
        publication.update(pr=pr, source_branch=source_branch)
    _current_order(publication)
    previous = root / "_manifest.yml"
    if not previous.exists():
        previous = root / "manifest.yml"
    entries = [path for path in root.iterdir() if path.name != ".git"]
    if entries:
        if previous.is_symlink() or not previous.is_file():
            raise ValueError("Not a generated documentation snapshot")
        existing = yaml.safe_load(previous.read_text(encoding="utf-8"))
        if (existing.get("generator") != "ci-context" or existing["publication"]["branch"] != branch
                or (pr is not None and (existing["publication"].get("pr") != pr
                    or existing["publication"].get("repository") != repository))):
            raise ValueError("Documentation snapshot identity mismatch")
        if _current_order(existing["publication"]) > _current_order(publication):
            raise ValueError("Cannot replace a newer documentation snapshot")
    for path in entries:
        if path.is_dir() and not path.is_symlink():
            shutil.rmtree(path)
        else:
            path.unlink()
    for name in sorted(inventory):
        path = _safe_file(source, name)
        target = root / PurePosixPath(name).relative_to("context")
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, target)
        if fingerprint(target) != inventory[name]:
            raise ValueError("Copied context checksum mismatch")
    context["publication"] = publication
    (root / manifest_name).write_text(yaml.safe_dump(context, sort_keys=False, allow_unicode=True), encoding="utf-8")
