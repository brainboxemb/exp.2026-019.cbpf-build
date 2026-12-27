"""
---
kind: tests
component: documentation
purpose: Test header parsing and the public CLI help.
context:
  architecture: ci/docs/architecture.md
---
"""

# These tests run the header parser on small example documents, including invalid input.
# They also invoke the public CLI help without starting a build or repository operation.
# They do not enforce this repository's file layout, authoring rules or agent setup.

import subprocess
from pathlib import Path

import pytest

from ci.ci_tools.documentation.header import parse_header

ROOT = Path(__file__).resolve().parents[3]

VALID_HEADER = """---
kind: implementation
component: example
purpose: >-
  Validate a request and return
  its observed result.
context:
  architecture: docs/architecture.md
---
"""


def test_header_reads_multiline_purpose_and_external_source():
    """context-06: Read a folded purpose and accept external source without a header.

    Scenario:
    - Supply YAML metadata whose purpose is folded across two lines.
    - Parse with required=True and expect the complete sentence with a space between the lines.
    - Parse ordinary external source text without a YAML header and expect an empty mapping.
    """
    expected = "Validate a request and return its observed result."
    assert parse_header(VALID_HEADER, required=True)["purpose"] == expected
    assert parse_header("External module.") == {}


@pytest.mark.parametrize(
    "old,new,diagnostic",
    [
        ("component: example", "component: example\nextra: unexpected", "Unknown"),
        ("component: example", "component: example\ncomponent: repeated", "unique"),
        ("component: example", "component: 123", "Invalid"),
        ("component: example\n", "", "Missing"),
        ("kind: implementation", "kind: unsupported", "Invalid"),
        ("context:\n  architecture: docs/architecture.md", "context: []", "Invalid"),
        ("---\nkind:", "Duplicate description.\n---\nkind:", "layout"),
    ],
)
def test_invalid_header_is_rejected(old, new, diagnostic):
    """context-06: Reject malformed or nonconforming authored metadata.

    Scenario:
    - Start with a valid implementation header. Replace one part with an unknown or duplicate key,
      wrong type, missing field, unsupported kind, invalid context or text before the YAML header.
    - Parse the modified header as required.
    - Expect ValueError containing the diagnostic corresponding to the changed part.
    """
    assert old in VALID_HEADER
    with pytest.raises(ValueError, match=diagnostic):
        parse_header(VALID_HEADER.replace(old, new, 1), required=True)


def test_change_request_header_validates_status():
    """context-06: Read valid change request metadata and reject an unsupported status.

    Scenario:
    - Supply a sample change request with ID CR-1 and status planned.
    - Parse using the change_request profile; expect planned.
    - Replace planned with unknown and expect ValueError identifying the invalid status.
    """
    document = """---
kind: change_request
component: example
purpose: Example change.
id: CR-1
title: Example change
status: planned
---
# CR 1 — Example change
"""
    assert parse_header(document, profile="change_request", required=True)["status"] == "planned"
    with pytest.raises(ValueError, match="Invalid documentation header value: status"):
        parse_header(
            document.replace("status: planned", "status: unknown"),
            profile="change_request",
            required=True,
        )


@pytest.mark.parametrize(
    "command,description,option",
    [
        ("context", "Generate the source navigation index", "--root"),
        ("hosted-publication", "Store build output or prepare Pages", "--local-source"),
    ],
)
def test_cli_help_describes_operation(command, description, option):
    """Help explains the requested operation and its options, not internal module metadata.

    Scenario:
    - Run python -m ci context --help or hosted-publication --help from the checkout.
    - Expect a successful subprocess, the operation description and --root or --local-source
      respectively.
    - Expect no kind: or component: metadata in the displayed help.
    """
    result = subprocess.run(
        ["python", "-m", "ci", command, "--help"],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    assert description in " ".join(result.stdout.split())
    assert option in result.stdout
    assert "kind:" not in result.stdout and "component:" not in result.stdout


@pytest.mark.parametrize("command", [[], ["remote"], ["check-route"]])
def test_cli_help_does_not_execute_operation(command):
    """Show command help without reading native event data or performing a repository operation.

    Scenario:
    - Request top-level, remote or check-route help in a subprocess.
    - Expect exit success and a usage line; for top-level help expect job, remote and check-route
      listed.
    - No event data or operation result is supplied for this help request.
    """
    result = subprocess.run(
        ["python", "-m", "ci", *command, "--help"],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    assert "usage:" in result.stdout.lower()
    if not command:
        assert all(name in result.stdout for name in ("job", "remote", "check-route"))
