"""Execute authenticated GitHub CLI requests.

---
kind: implementation
component: github
purpose: "Execute authenticated GitHub CLI requests."
context:
  architecture: ci/docs/architecture/execution.md
---
"""

import json
import subprocess


def gh_json(*args: str) -> dict:
    """Execute a GitHub read or write and return its actual response."""
    return json.loads(subprocess.run(
        ["gh", *args], check=True, capture_output=True, text=True
    ).stdout)
