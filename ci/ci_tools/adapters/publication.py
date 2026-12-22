"""Validate and stage selected retained build output without running a build.

Native API verification of producer identity and current source revision must
precede this local operation. The caller supplies the independently verified
expected identity; checksums alone cannot authenticate a producer.

---
kind: implementation
component: publication
purpose: "Validate and stage selected retained build output without running a build."
context:
  architecture: ci/docs/architecture/publication.md
---
"""

import html
import json
import re
import shutil
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory

from ..planning.publication import Publication
from ..planning.run_record import LEGACY_TASKS, compact_build, compact_job
from ..reporting.artifacts import fingerprint
from ..reporting.manifest import GROUPS


def _safe_file(root: Path, name: str) -> Path:
    """Reject traversal, ambiguous separators, symlinks and special files."""
    path = PurePosixPath(name)
    if (path.is_absolute() or path.as_posix() != name or ".." in path.parts
            or not path.parts or any(p.casefold() == ".git" for p in path.parts)
            or "\\" in name or ":" in name):
        raise ValueError("Invalid manifest path")
    current = root
    for part in path.parts:
        current = current / part
        if current.is_symlink():
            raise ValueError("Symlink in retained output")
    if not current.is_file():
        raise ValueError(f"Missing retained file: {name}")
    return current


def _json(root: Path, name: str) -> dict:
    value = json.loads(_safe_file(root, name).read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError("Expected evidence object")
    return value


def read_evidence(root: Path) -> tuple[str, dict, dict]:
    """Read retained job evidence or a schema-1 build record."""
    name = "job.json" if (root / "job.json").exists() else "run.json"
    evidence = _json(root, name)
    return name, evidence, evidence if name == "job.json" else evidence["metadata"]


def stage_publication(source: Path, destination: Path, request: Publication,
                      *, repository: str, run: int, attempt: int, revision: str,
                      run_number: int) -> dict:
    """Stage an isolated public directory from only the selected artifact files.

    Full output must have a successful MAIN verification and both package wheels.
    No raw logs, JUnit XML, arbitrary report Markdown or full internal metadata
    are copied into public output. The destination must not already exist.
    """
    request.artifact_names(run, attempt)
    if type(run_number) is not int or run_number < 1:
        raise ValueError("Invalid native run number")
    if not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError("Expected verified source revision")
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    manifest = _json(source, "manifest.json")
    evidence_name, evidence, metadata = read_evidence(source)
    native = evidence_name == "job.json"
    expected = {"repository": repository, "run_id": str(run), "run_attempt": str(attempt),
                "revision": revision, "source_state": "clean",
                "publication_environment": request.environment,
                "publication_policy": request.profile}
    if (manifest["schema_version"] != (2 if native else 1) or manifest["producer"] != metadata
            or manifest["passed"] is not True or evidence["passed"] is not True
            or any(metadata.get(k) != v for k, v in expected.items())):
        raise ValueError("Publication provenance or result mismatch")
    if request.environment == "test":
        if (metadata.get("event") != "pull_request"
                or metadata.get("ref") != f"refs/pull/{request.pr}/merge"):
            raise ValueError("Not the requested PR candidate")
    elif (metadata.get("event") not in ("push", "workflow_dispatch")
          or metadata.get("ref") != f"refs/heads/{request.environment}"):
        raise ValueError("Not the requested integrated branch")

    if native:
        # A full permanent job must be the fixed MAIN verification request,
        # not a successful ordinary development job.
        build = compact_job(evidence)
        if (request.profile != "full" or request.environment != "main"
                or evidence.get("request_file") not in ("ci/main-job.yml", "ci/jobs/main.yml")
                or evidence["exit_code"] != 0):
            raise ValueError("Expected complete MAIN verification job")
        planned = evidence["workflows"]
    else:
        planned = evidence["plan"]["tasks"]
        results = evidence["results"]
        known = set(LEGACY_TASKS)
        if (len(planned) != len(set(planned)) or not set(planned) <= known
                or [(r["task"], r["status"], r["exit_code"]) for r in results]
                != [(task, "passed", 0) for task in planned]):
            raise ValueError("Missing or unsuccessful task evidence")
        if request.profile == "full" and set(planned) != known:
            raise ValueError("Full publication requires every task")
        if "documentation" in request.groups and "docs-build" not in planned:
            raise ValueError("Documentation generation not verified")

    selected = {evidence_name}
    inventory = manifest["files"]
    if "reports/test-counts.json" in inventory:
        selected.add("reports/test-counts.json")
    for name in inventory:
        path = PurePosixPath(name)
        if (path.is_absolute() or path.as_posix() != name or ".." in path.parts
                or "\\" in name or ":" in name or not path.parts
                or any(p.casefold() == ".git" for p in path.parts)
                or (name != evidence_name and (len(path.parts) < 2 or path.parts[0] not in GROUPS))):
            raise ValueError("Invalid manifest path")
        if path.parts[0] in ("products", "documentation") and path.parts[0] in request.groups:
            selected.add(name)
    if "documentation" in request.groups and "documentation/index.html" not in selected:
        raise ValueError("Missing generated documentation")
    if "products" in request.groups:
        products = {name for name in selected if name.startswith("products/")}
        if (len(products) != 2 or any(not name.endswith(".whl") for name in products)
                or {str(PurePosixPath(name).parent) for name in products}
                != {"products/ci", "products/library"}
                or (not native and {name: inventory[name] for name in products} != evidence.get("wheels"))):
            raise ValueError("Expected two verified package wheels")

    for name in selected:
        if fingerprint(_safe_file(source, name)) != inventory.get(name):
            raise ValueError(f"Retained file checksum mismatch: {name}")

    counts = (_json(source, "reports/test-counts.json")
              if "reports/test-counts.json" in selected else None)
    if not native:
        build = compact_build(evidence, counts)
    content = {name.replace("products/", "downloads/", 1) if name.startswith("products/") else name:
               inventory[name] for name in selected if name.startswith(("documentation/", "products/"))}
    public = {"schema_version": 1, "repository": repository, "revision": revision,
              "run_id": run, "attempt": attempt, "run_number": run_number,
              "environment": request.environment, "profile": request.profile,
              "pr": request.pr, "build": build, "files": content}
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent) as directory:
        candidate = Path(directory) / "publication"
        candidate.mkdir()
        for name in sorted(selected - {evidence_name, "reports/test-counts.json"}):
            relative = name.replace("products/", "downloads/", 1) if name.startswith("products/") else name
            target = candidate / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(_safe_file(source, name), target)
            if fingerprint(target) != inventory[name]:
                raise ValueError("Copied output checksum mismatch")
        (candidate / "manifest.json").write_text(json.dumps(public, indent=2) + "\n", encoding="utf-8")
        rows = ("<li>Job passed</li>" + "".join(f"<li>{html.escape(name)}</li>" for name in planned)
                if native else "".join(f"<li>{html.escape(task)}: passed</li>" for task in planned))
        for group in ("tests", "reports"):
            (candidate / group).mkdir()
        tests = build["tests"]
        if native:
            test_rows = "<p>" + html.escape(str(tests) if tests is not None else "Test counts unavailable.") + "</p>"
        else:
            test_rows = ("<p>Test counts unavailable.</p>" if tests is None else
                     "<ul>" + "".join(
                         f'<li>{html.escape(row["task"])}: {html.escape(row["evidence"])} — '
                         f'{html.escape(str(row["counts"]))}</li>' for row in tests) + "</ul>")
        timing = "".join(f"<li>{key}: {value:.3f} s</li>"
                         for key, value in build["timing_s"].items())
        (candidate / "tests/index.html").write_text(
            '<!doctype html><meta charset="utf-8"><title>Tests</title><h1>Tests</h1>' + test_rows,
            encoding="utf-8")
        (candidate / "reports/index.html").write_text(
            '<!doctype html><meta charset="utf-8"><title>Build report</title>'
            f'<h1>Build report</h1><ul>{rows}</ul><h2>Timing</h2><ul>{timing}</ul>',
            encoding="utf-8")
        links = ('<p><a href="documentation/">Documentation</a></p>'
                 if "documentation" in request.groups else "")
        for name in sorted(selected):
            if name.startswith("products/"):
                link = html.escape(name.replace("products/", "downloads/", 1), quote=True)
                links += f'<p><a href="{link}">Download {html.escape(PurePosixPath(name).name)}</a></p>'
        (candidate / "index.html").write_text(
            f'<!doctype html><meta charset="utf-8"><title>CI publication</title>'
            f'<h1>{html.escape(request.directory)}</h1><p>Revision: {revision}</p>'
            f'<p>Run {run}, attempt {attempt}</p><ul>{rows}</ul>{links}'
            '<p><a href="tests/">Tests</a> · <a href="reports/">Report</a></p>',
            encoding="utf-8")
        candidate.rename(destination)
    return public
