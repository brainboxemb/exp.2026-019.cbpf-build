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
    """Invoke the authenticated GitHub CLI with explicit argument tokens.

    Args:
        *args: Arguments after gh, including any requested API method.

    Returns:
        Decoded JSON response from stdout; the response shape is endpoint-specific.

    Raises:
        OSError: The CLI cannot be started.
        subprocess.CalledProcessError: The requested command fails.
        json.JSONDecodeError: The response is not valid JSON.

    This adapter does not authorize operations or validate endpoint-specific
    response fields. The caller chooses whether the command reads or writes.
    """
    return json.loads(
        subprocess.run(["gh", *args], check=True, capture_output=True, text=True).stdout
    )
