"""
---
kind: implementation
component: context
purpose: Define the navigation file layout for the current generator and retained older indexes.
context:
  architecture: ci/docs/architecture/publication.md
  requirements: ci/docs/design/context.yml
---
"""

from dataclasses import dataclass
from pathlib import Path, PurePosixPath

GENERATOR = "ci-context"
_SECTIONS = (
    "use-cases",
    "requirements",
    "module_requirements",
    "architecture",
    "modules",
    "tests",
)


@dataclass(frozen=True)
class ContextLayout:
    """File names and permitted paths for one navigation schema version."""

    version: int

    def __post_init__(self) -> None:
        if type(self.version) is not int or self.version not in range(1, 6):
            raise ValueError("Context source identity mismatch")

    @property
    def manifest_name(self) -> str:
        """Return the manifest filename for this version."""
        return "_manifest.yml" if self.version >= 3 else "manifest.yml"

    @property
    def catalog_name(self) -> str:
        """Return the catalog filename for this version."""
        return "_catalog.yml" if self.version >= 3 else "catalog.yml"

    @property
    def sections(self) -> tuple[str, ...]:
        """Return the section names; module requirements have a separate file since version 5."""
        return (
            _SECTIONS
            if self.version >= 5
            else tuple(name for name in _SECTIONS if name != "module_requirements")
        )

    @property
    def flat_files(self) -> frozenset[str]:
        """Return all required files for a flat index."""
        return frozenset(
            (self.manifest_name, self.catalog_name, *(name + ".yml" for name in self.sections))
        )

    def check_inventory(self, paths: set[str]) -> None:
        """Require the exact file list for flat indexes; older layouts use variable paths.

        Implements context-03.
        """
        if self.version >= 4 and paths != {"context/" + name for name in self.flat_files}:
            raise ValueError("Unexpected or incomplete context inventory")

    def allows(self, path: PurePosixPath) -> bool:
        """Check a relative file path against this version's layout."""
        name = path.as_posix()
        if self.version >= 4:
            return name in self.flat_files
        if name in (self.manifest_name, self.catalog_name):
            return True
        parts = path.parts
        if self.version == 1:
            return (
                name == "README.md"
                or (parts[0] in ("tree", "contracts") and path.suffix == ".yml")
                or (parts[0] == "docs" and path.suffix == ".md")
            )
        # Versions 2 and 3 had separate directories for the CI and consumer projects.
        return parts[0] in ("ci", "consumer") and (
            (len(parts) == 2 and parts[1] == self.catalog_name)
            or (len(parts) == 3 and parts[1] in self.sections and path.suffix == ".yml")
        )


CURRENT_LAYOUT = ContextLayout(5)
LEGACY_LAYOUT = ContextLayout(1)


def existing_manifest(root: Path) -> Path:
    """Find the current manifest or its older filename before reading the existing index."""
    path = root / CURRENT_LAYOUT.manifest_name
    return path if path.exists() else root / LEGACY_LAYOUT.manifest_name
