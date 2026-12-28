"""
---
kind: tests
component: documentation
purpose: Test the documentation header parser with valid and invalid input.
tests:
  - ci/ci_tools/documentation/header.py
context:
  architecture: ci/docs/architecture.md
---
"""

# These tests run the header parser on small example documents, including invalid input.
# They do not enforce this repository's file layout, authoring rules or agent setup.

import pytest

from ci.ci_tools.documentation.header import parse_header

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
    """context-06: Read a folded purpose and accept external source without a header."""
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
    """context-06: Reject malformed or nonconforming authored metadata."""
    assert old in VALID_HEADER
    with pytest.raises(ValueError, match=diagnostic):
        parse_header(VALID_HEADER.replace(old, new, 1), required=True)


def test_change_request_header_validates_status():
    """context-06: Read valid change request metadata and reject an unsupported status."""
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
