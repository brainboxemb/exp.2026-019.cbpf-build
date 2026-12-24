"""Repository-local command entry point.

---
kind: implementation
component: entrypoint
purpose: "Repository-local command entry point."
context:
  architecture: ci/docs/architecture.md
---
"""

from .ci_tools.cli import main

raise SystemExit(main())
