"""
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
    """Decode the authenticated CLI response; the caller owns authorization.

    Raises:
        subprocess.CalledProcessError: CLI request failed.
        json.JSONDecodeError: Response is not valid JSON.
    """
    return json.loads(
        subprocess.run(["gh", *args], check=True, capture_output=True, text=True).stdout
    )
