---
kind: index
component: consumer
purpose: "Where to find the example project and its documentation."
---

# Example project

The root package is a small consumer fixture (`src/demo_library/`), independently built and tested by the CI tool. Its source owns the public `volume` contract; `tests/test_library.py` verifies it. CI tool requirements and design are separate: [CI documentation](../ci/docs/index.md). The [documentation specification](documentation-spec.md) applies to both products.
