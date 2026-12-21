"""Assemble bounded generated snapshot content, independently of transport."""

import html
import json
import re
import shutil
from datetime import datetime, timedelta
from pathlib import Path, PurePosixPath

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
