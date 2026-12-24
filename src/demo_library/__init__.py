"""Small consumer fixture, not the CBPF implementation.

---
kind: implementation
component: demo-library
purpose: "Small consumer fixture, not the CBPF implementation."
context:
  api: docs/api.yml
---
"""

from math import isfinite


def volume(x: float, y: float, z: float) -> float:
    """Calculate the volume of a box in cubic millimetres.

    Dimensions must be finite and strictly positive.
    """
    if not all(isfinite(dimension) and dimension > 0 for dimension in (x, y, z)):
        raise ValueError("Dimensions must be finite and positive.")
    return x * y * z
