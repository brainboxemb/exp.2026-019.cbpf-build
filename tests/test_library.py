"""
---
kind: tests
component: demo-library
purpose: "Verify the example library's public behavior."
context:
  api: docs/api.yml
---
"""

import pytest
from demo_library import volume


def test_volume():
    """Calculate the volume from three positive dimensions."""
    assert volume(10, 20, 30) == 6000


@pytest.mark.parametrize("dimensions", [
    (10, 0, 30), (-1, 20, 30), (10, 20, -1),
    (float("nan"), 20, 30), (10, float("inf"), 30),
])
def test_invalid_dimension(dimensions):
    """Reject invalid dimensions instead of returning a volume."""
    with pytest.raises(ValueError):
        volume(*dimensions)
