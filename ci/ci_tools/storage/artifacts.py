"""
---
kind: implementation
component: artifacts
purpose: "Calculate file hashes and list the CI and library wheel files."
context:
  architecture: ci/docs/architecture/publication.md
---
"""

import hashlib
from pathlib import Path


def fingerprint(file: Path) -> dict:
    """Return the file size and SHA-256 hash without reading the whole file into memory."""
    with file.open("rb") as stream:
        return {
            "size": file.stat().st_size,
            "sha256": hashlib.file_digest(stream, "sha256").hexdigest(),
        }


def wheel_manifest(output: Path) -> dict[str, dict]:
    """List and hash .whl files in the ci and library package folders."""
    # Older build artifacts use wheels/ instead of products/.
    folder = "products" if (output / "products").exists() else "wheels"
    return {
        file.relative_to(output).as_posix(): fingerprint(file)
        for group in ("ci", "library")
        for file in sorted((output / folder / group).glob("*.whl"))
        if file.is_file() and not file.is_symlink()
    }
