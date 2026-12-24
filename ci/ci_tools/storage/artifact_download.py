"""Download exact retained Actions artifacts into an isolated canonical tree.

---
kind: implementation
component: artifact-download
purpose: "Download exact retained Actions artifacts into an isolated canonical tree."
context:
  architecture: ci/docs/architecture/publication.md
---
"""

import re
import shutil
import stat
import subprocess
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from ..repository.github import gh_json


def find_artifact(repository: str, run: int, name: str) -> dict | None:
    """Query one exact artifact name; reject ambiguous or expired evidence."""
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
        raise ValueError("Expected OWNER/REPO")
    if type(run) is not int or run < 1:
        raise ValueError("Invalid run ID")
    if not re.fullmatch(
        r"build-(report|products|documentation|context|diagnostics|evidence)-[0-9]+-[0-9]+", name
    ):
        raise ValueError("Invalid build artifact name")
    response = gh_json(
        "api", f"repos/{repository}/actions/runs/{run}/artifacts?name={name}&per_page=100"
    )
    entries = response["artifacts"]
    if response["total_count"] != len(entries) or any(a["name"] != name for a in entries):
        raise ValueError("Unexpected artifact response")
    if not entries:
        return None
    if len(entries) != 1 or entries[0]["expired"] is not False:
        raise ValueError("Artifact is ambiguous or expired")
    artifact = entries[0]
    if type(artifact["id"]) is not int or artifact["id"] < 1:
        raise ValueError("Invalid artifact ID")
    return artifact


def _allowed(path: PurePosixPath, group: str) -> bool:
    if group == "report":
        return (
            path.as_posix() in ("manifest.json", "job.json", "run.json")
            or path.parts[0] == "reports"
        )
    if group == "diagnostics":
        return (
            path.parts[0] not in ("products", "documentation", "context", "reports")
            and path.parts[0] not in ("job.json", "run.json", "manifest.json", "record.json")
            and not any(part.startswith(".") for part in path.parts)
        )
    return path.parts[0] == group


def unpack(archive: Path, destination: Path, group: str) -> None:
    """Extract regular files only; refuse traversal, symlinks and collisions."""
    if group not in ("report", "products", "documentation", "context", "diagnostics"):
        raise ValueError("Invalid artifact group")
    with ZipFile(archive) as source:
        for entry in source.infolist():
            name = entry.filename.rstrip("/") if entry.is_dir() else entry.filename
            path = PurePosixPath(name)
            mode = stat.S_IFMT(entry.external_attr >> 16)
            if (
                not path.parts
                or path.is_absolute()
                or path.as_posix() != name
                or any(p in ("..", ".") or p.casefold() == ".git" for p in path.parts)
                or "\\" in name
                or ":" in name
                or not _allowed(path, group)
                or mode not in (0, stat.S_IFDIR if entry.is_dir() else stat.S_IFREG)
            ):
                raise ValueError("Unsafe artifact entry")
            target = destination
            for part in path.parts:
                target = target / part
                if target.is_symlink():
                    raise ValueError("Unsafe artifact destination")
            if entry.is_dir():
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                with source.open(entry) as stream, target.open("xb") as output:
                    shutil.copyfileobj(stream, output)


def download_group(
    repository: str, run: int, attempt: int, group: str, destination: Path, *, required: bool = True
) -> dict | None:
    """Fetch one exact artifact by native ID and return observed transfer size.

    A missing optional report is distinct from an invalid or expired artifact.
    """
    if (
        type(attempt) is not int
        or attempt < 1
        or group not in ("report", "products", "documentation", "context", "diagnostics")
    ):
        raise ValueError("Invalid attempt or artifact group")
    name = f"build-{group}-{run}-{attempt}"
    artifact = find_artifact(repository, run, name)
    if artifact is None:
        if required:
            raise ValueError(f"Missing artifact: {name}")
        return None
    with TemporaryDirectory() as directory:
        archive = Path(directory) / "artifact.zip"
        with archive.open("wb") as stream:
            subprocess.run(
                ["gh", "api", f"repos/{repository}/actions/artifacts/{artifact['id']}/zip"],
                stdout=stream,
                stderr=subprocess.PIPE,
                check=True,
            )
        size = archive.stat().st_size
        unpack(archive, destination, group)
    return {"name": name, "id": artifact["id"], "downloaded_bytes": size}
