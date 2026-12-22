"""Assemble bounded generated snapshot content, independently of transport."""

import html
import json
import re
import shutil
from datetime import datetime, timedelta
from pathlib import Path, PurePosixPath

from .publication import _safe_file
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


def apply_build(root: Path, staged: Path, request: Publication) -> None:
    """Keep only verified reusable products and documentation for MAIN/DEV.

    The prepared website is already validated. Copy canonical product names
    and hashes from that isolated directory; do not download artifacts twice.
    """
    if request.environment not in ("main", "dev") or request.profile != "full":
        raise ValueError("Only complete permanent output belongs in build")
    manifest = _assert_public(staged, request)
    destination = _directory(root, request.environment)
    if destination.exists():
        if _current_order(_read_json(destination / "manifest.json")) > _current_order(manifest):
            raise ValueError("Cannot replace a newer build")
        shutil.rmtree(destination)
    destination.mkdir(parents=True)
    files = {}
    for group, canonical in (("downloads", "products"), ("documentation", "documentation")):
        source = staged / group
        if not source.is_dir():
            raise ValueError("Missing reusable output")
        for path in sorted(source.rglob("*")):
            if path.is_file():
                relative = path.relative_to(source)
                name = (Path(canonical) / relative).as_posix()
                expected = manifest["files"].get((Path(group) / relative).as_posix())
                target = destination / name
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(path, target)
                if expected is None or fingerprint(target) != expected:
                    raise ValueError("Reusable output checksum mismatch")
                files[name] = expected
    expected_names = {name.replace("downloads/", "products/", 1) if name.startswith("downloads/")
                      else name for name in manifest["files"]}
    if set(files) != expected_names:
        raise ValueError("Incomplete reusable output")
    _write_json(destination / "manifest.json", {**manifest, "files": files})


def apply_run(root: Path, record: dict, *, now: datetime, retention_days: int = 30) -> None:
    """Upsert one compact attempt and prune old records by native timestamp.

    Git history remains one commit; historical records are explicit files.
    The trusted writer supplies the current UTC time and native run record.
    """
    if now.tzinfo is None or type(retention_days) is not int or retention_days < 1:
        raise ValueError("Invalid retention policy")
    cutoff = now - timedelta(days=retention_days)
    runs = _directory(root, "runs")
    runs.mkdir(exist_ok=True)
    run, attempt = record["run_id"], record["attempt"]
    if any(type(n) is not int or n < 1 for n in (run, attempt)):
        raise ValueError("Invalid run identity")
    for path in runs.iterdir():
        if path.is_symlink() or not path.is_dir() or not re.fullmatch(r"[1-9][0-9]*-[1-9][0-9]*", path.name):
            raise ValueError("Unexpected run snapshot entry")
        existing = _read_json(path / "record.json")
        if timestamp(existing["updated_at"]) < cutoff:
            shutil.rmtree(path)
    if timestamp(record["updated_at"]) >= cutoff:
        _write_json(_directory(runs, f"{run}-{attempt}") / "record.json", record)


def apply_run_attempt(root: Path, record: dict) -> None:
    """Write exactly one compact native attempt, refusing a different identity."""
    from ..planning.storage import run_branch

    run_branch(record["run_id"], record["attempt"])
    timestamp(record["updated_at"])
    entries = [p for p in root.iterdir() if p.name != ".git"]
    target = root / "record.json"
    if entries:
        if entries != [target]:
            raise ValueError("Unexpected run attempt snapshot entries")
        previous = _read_json(target)
        if previous != record:
            raise ValueError("Run attempt snapshot already contains different evidence")
    _write_json(target, record)


def apply_context(root: Path, source: Path, *, repository: str, branch: str,
                  revision: str, run: int, attempt: int, run_number: int) -> None:
    """Replace one documentation ref using verified context bytes, without HTML."""
    import yaml

    if branch not in ("main", "dev"):
        raise ValueError("Invalid documentation branch")
    manifest = _read_json(source / "manifest.json")
    evidence = _read_json(source / "run.json")
    metadata = evidence["metadata"]
    expected = {"repository": repository, "revision": revision, "source_state": "clean",
                "run_id": str(run), "run_attempt": str(attempt), "ref": f"refs/heads/{branch}"}
    if (manifest["schema_version"] != 1 or manifest["producer"] != metadata
            or manifest["passed"] is not True or evidence["passed"] is not True
            or metadata.get("event") not in ("push", "workflow_dispatch")
            or any(metadata.get(key) != value for key, value in expected.items())
            or fingerprint(_safe_file(source, "run.json")) != manifest["files"]["run.json"]):
        raise ValueError("Context producer mismatch")
    inventory = manifest["context_files"]
    if not {"context/manifest.yml", "context/catalog.yml"} <= set(inventory):
        raise ValueError("Incomplete context inventory")
    actual = {}
    for path in (source / "context").rglob("*"):
        if path.is_symlink():
            raise ValueError("Unsafe context file")
        if path.is_file():
            name = path.relative_to(source).as_posix()
            relative = path.relative_to(source / "context")
            if not (relative.as_posix() in ("manifest.yml", "catalog.yml", "README.md")
                    or (relative.parts[0] in ("tree", "contracts") and path.suffix == ".yml")
                    or (relative.parts[0] == "docs" and path.suffix == ".md")):
                raise ValueError("Unexpected context file")
            actual[name] = fingerprint(path)
    if actual != inventory:
        raise ValueError("Context inventory or checksum mismatch")
    context = yaml.safe_load(_safe_file(source, "context/manifest.yml").read_text(encoding="utf-8"))
    if (not isinstance(context, dict) or context.get("generator") != "ci-context"
            or context.get("schema_version") != 1 or context.get("source_revision") != revision
            or context.get("source_state") != "clean" or context.get("entry") != "catalog.yml"):
        raise ValueError("Context source identity mismatch")
    publication = {"repository": repository, "branch": branch, "revision": revision,
                   "run_id": run, "attempt": attempt, "run_number": run_number}
    _current_order(publication)
    previous = root / "manifest.yml"
    entries = [path for path in root.iterdir() if path.name != ".git"]
    if entries:
        if previous.is_symlink() or not previous.is_file():
            raise ValueError("Not a generated documentation snapshot")
        existing = yaml.safe_load(previous.read_text(encoding="utf-8"))
        if existing.get("generator") != "ci-context" or existing["publication"]["branch"] != branch:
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
    previous.write_text(yaml.safe_dump(context, sort_keys=False, allow_unicode=True), encoding="utf-8")
