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


class BuildLogHistory:
    """Stage a build branch's bounded log history before replacing its files."""

    def __init__(self, root: Path, destination: Path) -> None:
        self.root = root
        self.destination = destination

    def stage(self, source: Path, old: dict | None, record: dict) -> str | None:
        """Keep the ten newest available logs by original run and attempt number.

        Implements hosted-publication-07.

        Read the old flat log if present. Never modify the original artifacts.
        """
        retained = self.root / "logs/build"
        if (self.root / "logs").is_symlink() or retained.is_symlink():
            raise ValueError("Unsafe build log directory")
        if retained.exists():
            if not retained.is_dir():
                raise ValueError("Invalid build log directory")
            for path in retained.iterdir():
                _order(path)
                shutil.copyfile(path, self.destination / path.name)
        if old is not None:
            self._add_log(self.root, old)
        name = self._add_log(source, record)
        for path in sorted(self.destination.iterdir(), key=_order, reverse=True)[_LIMIT:]:
            path.unlink()
        return f"logs/build/{name}" if name and (self.destination / name).is_file() else None

    def _add_log(self, source: Path, record: dict) -> str | None:
        log = source / "logs/woodpecker.log"
        if (source / "logs").is_symlink() or log.is_symlink():
            raise ValueError("Unsafe build log")
        if not log.exists():
            return None
        if not log.is_file():
            raise ValueError("Invalid build log")
        name = _name(record)
        destination = self.destination / name
        header = (
            f"Run: {record['run_id']}\nAttempt: {record['attempt']}\n"
            f"Run number: {record['run_number']}\nSource: {record['head_sha']}\n\n"
        ).encode()
        if destination.exists():
            # Restoring the same attempt must not change the saved log.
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
