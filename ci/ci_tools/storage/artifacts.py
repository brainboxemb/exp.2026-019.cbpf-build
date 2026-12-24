"""Describe and verify the actual wheel files produced by a build.

---
kind: implementation
component: artifacts
purpose: "Describe and verify the actual wheel files produced by a build."
context:
  architecture: ci/docs/architecture/publication.md
---
"""

import hashlib
from pathlib import Path


def fingerprint(file: Path) -> dict:
    """Return file size and SHA-256 without loading the complete wheel."""
    with file.open("rb") as stream:
        return {
            "size": file.stat().st_size,
            "sha256": hashlib.file_digest(stream, "sha256").hexdigest(),
        }


def wheel_manifest(output: Path) -> dict[str, dict]:
    """Inventory the two package output locations, not arbitrary build files."""
    # Old retained artifacts remain readable during the retention period.
    folder = "products" if (output / "products").exists() else "wheels"
    return {
        file.relative_to(output).as_posix(): fingerprint(file)
        for group in ("ci", "library")
        for file in sorted((output / folder / group).glob("*.whl"))
        if file.is_file() and not file.is_symlink()
    }
