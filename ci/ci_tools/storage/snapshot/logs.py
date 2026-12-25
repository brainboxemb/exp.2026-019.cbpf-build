"""
---
kind: implementation
component: snapshot-content
purpose: "Keep one combined build log per original run attempt and retain only the ten newest available logs."
context:
  architecture: ci/docs/architecture/publication.md
  requirements: ci/docs/design/hosted-publication.yml
---
"""

import re
import shutil
from pathlib import Path

from .metadata import producer_order

_LIMIT = 10
_LOG_NAME = re.compile(r"([1-9][0-9]*)-([1-9][0-9]*)-([1-9][0-9]*)\.log")


def _name(record: dict) -> str:
    number, attempt = producer_order(record)
    run = record["run_id"]
    if type(run) is not int or run < 1:
        raise ValueError("Invalid build log identity")
    return f"{number}-{attempt}-{run}.log"


def _order(path: Path) -> tuple[int, int, int]:
    match = _LOG_NAME.fullmatch(path.name)
    if match is None or path.is_symlink() or not path.is_file():
        raise ValueError("Invalid retained build log")
    return tuple(map(int, match.groups()))


def _add_log(source: Path, history: Path, record: dict) -> str | None:
    log = source / "logs/woodpecker.log"
    if (source / "logs").is_symlink() or log.is_symlink():
        raise ValueError("Unsafe build log")
    if not log.exists():
        return None
    if not log.is_file():
        raise ValueError("Invalid build log")
    name = _name(record)
    destination = history / name
    header = (
        f"Run: {record['run_id']}\nAttempt: {record['attempt']}\n"
        f"Run number: {record['run_number']}\nSource: {record['head_sha']}\n\n"
    ).encode("utf-8")
    if destination.exists():
        # A recovered attempt is not a new log and cannot silently rewrite its bytes.
        with destination.open("rb") as previous, log.open("rb") as incoming:
            if previous.read(len(header)) != header:
                raise ValueError("Build log identity mismatch")
            while True:
                chunk = incoming.read(65536)
                if previous.read(len(chunk) or 1) != chunk:
                    raise ValueError("Build log content mismatch")
                if not chunk:
                    break
    else:
        with destination.open("wb") as file, log.open("rb") as incoming:
            file.write(header)
            shutil.copyfileobj(incoming, file)
    return name


def retain_build_logs(
    root: Path, source: Path, history: Path, old: dict | None, record: dict
) -> str | None:
    """Stage at most ten distinct available logs, ordered by original producer.

    Implements hosted-publication-07.

    Existing single-attempt snapshots can supply their latest original log.
    The original artifacts are unchanged. Git ref mutation belongs to the caller.
    """
    retained = root / "logs/build"
    if (root / "logs").is_symlink() or retained.is_symlink():
        raise ValueError("Unsafe build log directory")
    if retained.exists():
        if not retained.is_dir():
            raise ValueError("Invalid build log directory")
        for path in retained.iterdir():
            _order(path)
            shutil.copyfile(path, history / path.name)
    if old is not None:
        _add_log(root, history, old)
    name = _add_log(source, history, record)
    for path in sorted(history.iterdir(), key=_order, reverse=True)[_LIMIT:]:
        path.unlink()
    return f"logs/build/{name}" if name and (history / name).is_file() else None
