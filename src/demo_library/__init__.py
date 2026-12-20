"""Small consumer fixture, not the CBPF implementation."""

def volume(x: float, y: float, z: float) -> float:
    """Calculate the volume of a box in cubic millimetres."""
    if min(x, y, z) <= 0:
        raise ValueError("Dimensions must be positive.")
    return x * y * z
