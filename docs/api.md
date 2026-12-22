---
kind: api
component: consumer
purpose: "Public Python interface of the example library."
---

# Example library API

Package: `cbpf-build-demo-library`. Import name: `demo_library`.

## volume

```python
def volume(x: float, y: float, z: float) -> float
```

- Inputs: three finite dimensions greater than zero, in millimetres.
- Result: the product of the dimensions, in cubic millimetres.
- Invalid dimensions raise `ValueError`.

```python
from demo_library import volume

assert volume(2, 3, 4) == 24
```

Implementation: `src/demo_library/__init__.py`. Tests: `tests/test_library.py`.
