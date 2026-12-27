"""
---
kind: implementation
component: application
purpose: "Public entry point for CI operations."
context:
  architecture: ci/docs/architecture.md
---
"""

from ..execution.definition import JobDefinition as JobDefinition
from .application import CIApplication as CIApplication
