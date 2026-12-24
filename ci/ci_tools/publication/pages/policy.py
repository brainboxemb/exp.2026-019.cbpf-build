"""Plan the minimum artifact groups for a requested publication profile.

---
kind: implementation
component: publication
purpose: "Plan the minimum artifact groups for a requested publication profile."
context:
  architecture: ci/docs/architecture/publication.md
---
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Publication:
    """Destination and profile selected by the trusted caller."""

    environment: str
    profile: str
    pr: int | None = None

    def __post_init__(self) -> None:
        """Reject invalid environment, PR number or output profile combinations."""
        if self.environment == "test":
            if type(self.pr) is not int or self.pr < 1:
                raise ValueError("TEST requires a positive PR number")
        elif self.environment not in ("main", "dev") or self.pr is not None:
            raise ValueError("Invalid publication destination")
        if self.profile not in ("report", "documentation", "full"):
            raise ValueError("Invalid publication profile")
        if self.environment != "test" and self.profile != "full":
            raise ValueError("Permanent publication requires full output")

    @property
    def directory(self) -> str:
        """Return the relative Pages directory, never a user-supplied path."""
        return f"test/pr-{self.pr}" if self.environment == "test" else self.environment

    @property
    def groups(self) -> tuple[str, ...]:
        """Determine required independent artifact groups before transfer."""
        if self.profile == "report":
            return ("report",)
        if self.profile == "documentation":
            return ("report", "documentation")
        return ("report", "documentation", "products")

    def artifact_names(self, run: int, attempt: int) -> tuple[str, ...]:
        """Name exact attempt artifacts, not every artifact of a run."""
        if any(type(n) is not int or n < 1 for n in (run, attempt)):
            raise ValueError("Invalid run or attempt")
        return tuple(f"build-{group}-{run}-{attempt}" for group in self.groups)
